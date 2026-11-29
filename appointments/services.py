"""
appointments/services.py

Business logic for generating 30-minute free slots and safely booking
an appointment inside a database transaction.
"""

from datetime import datetime, timedelta

from django.db import IntegrityError, transaction
from django.utils import timezone

from billing.models import Billing
from doctors.models import Availability
from .models import Appointment

SLOT_DURATION_MINUTES = 30


class BookingError(Exception):
    """Raised when an appointment booking request violates a business rule."""


def generate_availability_slots(doctor, appt_date):
    """
    Generate all valid 30-minute slot start times for `doctor` on `appt_date`
    based on their weekly Availability blocks for that weekday.
    """
    weekday = appt_date.weekday()  # 0=Monday .. 6=Sunday
    blocks = Availability.objects.filter(
        doctor=doctor,
        day_of_week=weekday,
    ).order_by('start_time')

    slots = []
    delta = timedelta(minutes=SLOT_DURATION_MINUTES)

    for block in blocks:
        current_dt = datetime.combine(appt_date, block.start_time)
        end_dt = datetime.combine(appt_date, block.end_time)
        while current_dt + delta <= end_dt:
            slots.append(current_dt.time())
            current_dt += delta

    return slots


def get_free_slots(doctor, appt_date):
    """
    Return the free 30-minute slots (list of datetime.time) for `doctor` on
    `appt_date`, excluding slots in the past and slots already booked
    (status != 'cancelled').
    """
    now = timezone.localtime(timezone.now())
    today = now.date()

    # Entire date is in the past -> no bookable slots
    if appt_date < today:
        return []

    all_slots = generate_availability_slots(doctor, appt_date)
    if not all_slots:
        return []

    # Cancelled appointments do NOT hold the slot; scheduled/completed ones do
    booked_times = set(
        Appointment.objects
        .filter(doctor=doctor, appt_date=appt_date)
        .exclude(status=Appointment.CANCELLED)
        .values_list('time_slot', flat=True)
    )

    free_slots = []
    for slot_time in all_slots:
        # Exclude slots on today's date whose start time has already passed
        if appt_date == today and slot_time <= now.time():
            continue
        if slot_time in booked_times:
            continue
        free_slots.append(slot_time)

    return free_slots


def _ensure_booking_invoice(appointment, doctor, reset_if_exists=False):
    """
    Ensure a Billing record exists at booking time using get_or_create so there
    is never more than one per appointment. When reusing a previously cancelled
    appointment slot, reset any prior void/refunded invoice back to unpaid.
    """
    invoice, created = Billing.objects.get_or_create(
        appointment=appointment,
        defaults={
            'amount': doctor.consultation_fee,
            'payment_status': Billing.UNPAID,
        },
    )
    if not created and reset_if_exists:
        invoice.amount = doctor.consultation_fee
        invoice.payment_status = Billing.UNPAID
        invoice.payment_method = ''
        invoice.transaction_id = ''
        invoice.paid_at = None
        invoice.save(
            update_fields=[
                'amount',
                'payment_status',
                'payment_method',
                'transaction_id',
                'paid_at',
            ]
        )
    return invoice


def _handle_cancellation_invoice(locked_appt):
    """
    When an appointment is cancelled:
      - an unpaid invoice becomes 'void'
      - a paid invoice becomes 'refunded' (simulated)
    """
    invoice = (
        Billing.objects
        .select_for_update()
        .filter(appointment=locked_appt)
        .first()
    )
    if invoice is None:
        return
    if invoice.payment_status == Billing.UNPAID:
        invoice.payment_status = Billing.VOID
        invoice.save(update_fields=['payment_status'])
    elif invoice.payment_status == Billing.PAID:
        invoice.payment_status = Billing.REFUNDED
        invoice.save(update_fields=['payment_status'])


def book_appointment(patient, doctor, appt_date, time_slot):
    """
    Validate and book a 30-minute appointment slot inside transaction.atomic().
    Creates one unpaid Billing record in the same transaction (via get_or_create).

    Raises BookingError with one of:
      - "Cannot book a past time"
      - "Doctor not available at this time"
      - "Slot already booked"

    If a cancelled Appointment row already exists for (doctor, appt_date, time_slot),
    that row is reused instead of inserting a duplicate that would violate
    UniqueConstraint(doctor, appt_date, time_slot).
    """
    now = timezone.localtime(timezone.now())
    today = now.date()

    # 1. Reject past dates or past times today
    if appt_date < today or (appt_date == today and time_slot <= now.time()):
        raise BookingError('Cannot book a past time')

    # 2. Reject times outside the doctor's availability for that weekday
    valid_slots = generate_availability_slots(doctor, appt_date)
    if time_slot not in valid_slots:
        raise BookingError('Doctor not available at this time')

    # 3. Lock the slot row inside an atomic transaction to prevent race conditions
    with transaction.atomic():
        existing = (
            Appointment.objects
            .select_for_update()
            .filter(doctor=doctor, appt_date=appt_date, time_slot=time_slot)
            .first()
        )

        if existing is not None:
            if existing.status != Appointment.CANCELLED:
                raise BookingError('Slot already booked')

            # Reuse cancelled row so UniqueConstraint(doctor, appt_date, time_slot) holds
            existing.patient = patient
            existing.status = Appointment.SCHEDULED
            existing.save(update_fields=['patient', 'status'])
            _ensure_booking_invoice(existing, doctor, reset_if_exists=True)
            return existing

        try:
            appointment = Appointment.objects.create(
                patient=patient,
                doctor=doctor,
                appt_date=appt_date,
                time_slot=time_slot,
                status=Appointment.SCHEDULED,
            )
        except IntegrityError:
            raise BookingError('Slot already booked')

        _ensure_booking_invoice(appointment, doctor)
        return appointment


def cancel_patient_appointment(patient, appointment):
    """
    Cancel a patient's own upcoming scheduled appointment inside transaction.atomic(),
    voiding an unpaid invoice or refunding a paid invoice.
    """
    with transaction.atomic():
        locked_appt = (
            Appointment.objects
            .select_for_update()
            .get(pk=appointment.pk, patient=patient)
        )

        if locked_appt.status != Appointment.SCHEDULED:
            raise BookingError('Only scheduled appointments can be cancelled.')

        if not locked_appt.is_upcoming:
            raise BookingError('Past appointments cannot be cancelled.')

        locked_appt.status = Appointment.CANCELLED
        locked_appt.save(update_fields=['status'])
        _handle_cancellation_invoice(locked_appt)

    return locked_appt


def update_appointment_status(doctor, appointment, new_status):
    """
    Update a scheduled appointment's status for its owning doctor inside
    transaction.atomic().
      - When marked completed, ensures a Billing record exists (invoices are
        normally created at booking time).
      - When marked cancelled, voids an unpaid invoice or refunds a paid invoice.
    """
    if new_status not in (Appointment.COMPLETED, Appointment.CANCELLED):
        raise BookingError('Invalid status action.')

    with transaction.atomic():
        # Lock the appointment row so concurrent completions cannot duplicate work
        locked_appt = (
            Appointment.objects
            .select_for_update()
            .select_related('doctor')
            .get(pk=appointment.pk, doctor=doctor)
        )

        if locked_appt.status != Appointment.SCHEDULED:
            raise BookingError('Only scheduled appointments can be updated.')

        if new_status == Appointment.CANCELLED and not locked_appt.is_upcoming:
            raise BookingError('Past appointments cannot be cancelled.')

        locked_appt.status = new_status
        locked_appt.save(update_fields=['status'])

        if new_status == Appointment.COMPLETED:
            # Invoice is created at booking; completion only guarantees one exists
            Billing.objects.get_or_create(
                appointment=locked_appt,
                defaults={
                    'amount':         locked_appt.doctor.consultation_fee,
                    'payment_status': Billing.UNPAID,
                },
            )
        elif new_status == Appointment.CANCELLED:
            _handle_cancellation_invoice(locked_appt)

    return locked_appt
