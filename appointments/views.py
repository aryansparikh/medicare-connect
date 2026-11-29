"""
appointments/views.py

Mission 3A views (patient-only booking flow and confirmation page):
  - book_appointment_view      : 4-step progressive booking flow
                                 (Specialization -> Doctor -> Date -> Free Slot)
  - booking_confirmation_view  : displays booked appointment summary
"""

from datetime import date, time

from django.contrib import messages
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.decorators import role_required
from doctors.models import Doctor, Specialization
from patients.models import Patient
from .models import Appointment
from .services import (
    BookingError,
    book_appointment,
    get_free_slots,
    update_appointment_status,
)


def _build_booking_context(spec_id=None, doctor_id=None, date_str=None):
    """
    Build template context for the progressive booking flow so GET and
    invalid POST re-renders share the exact same selection logic.
    """
    today = timezone.localtime(timezone.now()).date()
    specializations = Specialization.objects.all()

    selected_spec = None
    if spec_id:
        try:
            selected_spec = Specialization.objects.get(pk=int(spec_id))
        except (Specialization.DoesNotExist, ValueError):
            selected_spec = None

    selected_doctor = None
    if doctor_id:
        try:
            candidate = Doctor.objects.select_related('user', 'specialization').get(pk=int(doctor_id))
            if selected_spec is None:
                selected_spec = candidate.specialization
                selected_doctor = candidate
            elif candidate.specialization_id == selected_spec.id:
                selected_doctor = candidate
        except (Doctor.DoesNotExist, ValueError):
            selected_doctor = None

    doctors = (
        Doctor.objects.filter(specialization=selected_spec)
        .select_related('user', 'specialization')
        if selected_spec
        else Doctor.objects.none()
    )

    doctor_availability = (
        selected_doctor.availability_slots.all()
        if selected_doctor
        else []
    )

    selected_date = None
    if date_str:
        try:
            selected_date = date.fromisoformat(date_str.strip())
        except ValueError:
            selected_date = None

    free_slots = []
    date_warning = None
    if selected_doctor and selected_date:
        if selected_date < today:
            date_warning = 'Cannot book a past time'
        else:
            free_slots = get_free_slots(selected_doctor, selected_date)

    return {
        'today':               today,
        'specializations':     specializations,
        'selected_spec':       selected_spec,
        'doctors':             doctors,
        'selected_doctor':     selected_doctor,
        'doctor_availability': doctor_availability,
        'selected_date':       selected_date,
        'free_slots':          free_slots,
        'date_warning':        date_warning,
    }


@role_required('patient')
def book_appointment_view(request):
    """
    Patient booking page.
      - GET  : step-by-step selection via query params (?specialization=&doctor=&date=)
      - POST : validates and books the selected slot inside an atomic transaction
    """
    if request.method == 'POST':
        spec_id   = request.POST.get('specialization')
        doctor_id = request.POST.get('doctor')
        date_str  = request.POST.get('appt_date')
        time_str  = request.POST.get('time_slot')

        if not doctor_id or not date_str or not time_str:
            messages.error(request, 'Please select a doctor, date, and time slot.')
        else:
            doctor = get_object_or_404(Doctor, pk=doctor_id)
            try:
                appt_date = date.fromisoformat(date_str.strip())
                time_slot = time.fromisoformat(time_str.strip())
            except ValueError:
                messages.error(request, 'Please enter a valid date and time slot.')
            else:
                patient, _ = Patient.objects.get_or_create(user=request.user)
                try:
                    appointment = book_appointment(patient, doctor, appt_date, time_slot)
                except BookingError as exc:
                    messages.error(request, str(exc))
                else:
                    messages.success(request, 'Appointment booked successfully!')
                    return redirect('appointments:confirmation', pk=appointment.pk)

        context = _build_booking_context(spec_id=spec_id, doctor_id=doctor_id, date_str=date_str)
        return render(request, 'appointments/book.html', context)

    # GET request
    context = _build_booking_context(
        spec_id=request.GET.get('specialization'),
        doctor_id=request.GET.get('doctor'),
        date_str=request.GET.get('date'),
    )
    return render(request, 'appointments/book.html', context)


@role_required('patient')
def booking_confirmation_view(request, pk):
    """Show confirmation details for a newly booked appointment (patient's own only)."""
    patient, _ = Patient.objects.get_or_create(user=request.user)
    appointment = get_object_or_404(
        Appointment.objects.select_related(
            'doctor__user', 'doctor__specialization', 'patient__user'
        ),
        pk=pk,
        patient=patient,
    )
    return render(request, 'appointments/confirmation.html', {'appointment': appointment})


# ── Mission 3B: Patient appointments & cancellation ──────────────────────────

@role_required('patient')
def patient_appointments_view(request):
    """Show the logged-in patient's own upcoming and past appointments."""
    patient, _ = Patient.objects.get_or_create(user=request.user)
    now = timezone.localtime(timezone.now())
    upcoming_filter = Q(appt_date__gt=now.date()) | Q(
        appt_date=now.date(), time_slot__gt=now.time()
    )

    qs = Appointment.objects.filter(patient=patient).select_related(
        'doctor__user', 'doctor__specialization'
    )
    upcoming_appointments = qs.filter(upcoming_filter).order_by('appt_date', 'time_slot')
    past_appointments     = qs.exclude(upcoming_filter).order_by('-appt_date', '-time_slot')

    return render(request, 'appointments/patient_appointments.html', {
        'upcoming_appointments': upcoming_appointments,
        'past_appointments':     past_appointments,
    })


@require_POST
@role_required('patient')
def cancel_appointment_view(request, pk):
    """
    Cancel the logged-in patient's own upcoming scheduled appointment.
    Past appointments and other patients' appointments are rejected.
    """
    patient, _ = Patient.objects.get_or_create(user=request.user)
    appointment = get_object_or_404(Appointment, pk=pk, patient=patient)

    if appointment.status != Appointment.SCHEDULED:
        messages.error(request, 'Only scheduled appointments can be cancelled.')
    elif not appointment.is_upcoming:
        messages.error(request, 'Past appointments cannot be cancelled.')
    else:
        appointment.status = Appointment.CANCELLED
        appointment.save(update_fields=['status'])
        messages.success(request, 'Appointment cancelled successfully.')

    return redirect('appointments:patient_list')


# ── Mission 3B: Doctor appointments & status updates ─────────────────────────

@role_required('doctor')
def doctor_appointments_view(request):
    """Show only the logged-in doctor's own appointments."""
    doctor = get_object_or_404(Doctor, user=request.user)
    now = timezone.localtime(timezone.now())
    upcoming_filter = Q(appt_date__gt=now.date()) | Q(
        appt_date=now.date(), time_slot__gt=now.time()
    )

    qs = Appointment.objects.filter(doctor=doctor).select_related('patient__user')
    upcoming_appointments = qs.filter(upcoming_filter).order_by('appt_date', 'time_slot')
    past_appointments     = qs.exclude(upcoming_filter).order_by('-appt_date', '-time_slot')

    return render(request, 'appointments/doctor_appointments.html', {
        'doctor':                doctor,
        'upcoming_appointments': upcoming_appointments,
        'past_appointments':     past_appointments,
    })


@require_POST
@role_required('doctor')
def update_appointment_status_view(request, pk):
    """
    Allow the owning doctor to mark a scheduled appointment as completed or cancelled.
    Completing an appointment atomically generates an unpaid Billing invoice.
    """
    doctor = get_object_or_404(Doctor, user=request.user)
    appointment = get_object_or_404(Appointment, pk=pk, doctor=doctor)

    new_status = request.POST.get('status')
    try:
        updated = update_appointment_status(doctor, appointment, new_status)
    except BookingError as exc:
        messages.error(request, str(exc))
    else:
        messages.success(
            request,
            f'Appointment marked as {updated.get_status_display().lower()}.',
        )

    return redirect('appointments:doctor_list')
