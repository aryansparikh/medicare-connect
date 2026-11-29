"""
billing/views.py

Mission 4, 8A, and 8B views:
  - patient_billing_view   : patient sees only their own invoices + total unpaid
  - pay_appointment_view   : simulated payment gateway checkout (patient owner only)
  - payment_receipt_view   : printable payment receipt (patient owner only)
  - payment_failed_view    : payment failure summary with retry / pay later options
  - admin_invoices_view    : admin sees all invoices, filterable by status
  - mark_invoice_paid_view : admin marks an unpaid invoice paid via cash (POST only)
"""

import secrets
from decimal import Decimal

from django.conf import settings
from django.contrib import messages
from django.db import transaction
from django.db.models import Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.decorators import role_required
from appointments.models import Appointment
from patients.models import Patient
from .models import Billing

VALID_STATUS_FILTERS = (
    Billing.UNPAID,
    Billing.PAID,
    Billing.REFUNDED,
    Billing.VOID,
)

ONLINE_PAYMENT_METHODS = (
    Billing.UPI,
    Billing.CARD,
    Billing.NETBANKING,
    Billing.WALLET,
)


def _generate_transaction_id():
    """Return a simulated gateway reference formatted as 'TXN' + 10 random digits."""
    digits = ''.join(secrets.choice('0123456789') for _ in range(10))
    return f'TXN{digits}'


def _get_owned_appointment_or_403(request, appointment_id):
    """
    Fetch `appointment_id` and enforce ownership by the logged-in patient.
    Returns (patient, appointment, None) on success, or (None, None, 403_response)
    if another patient attempts to access it.
    """
    patient, _ = Patient.objects.get_or_create(user=request.user)
    appointment = get_object_or_404(
        Appointment.objects.select_related(
            'patient__user',
            'doctor__user',
            'doctor__specialization',
        ),
        pk=appointment_id,
    )
    if appointment.patient_id != patient.id:
        return None, None, render(request, '403.html', status=403)
    return patient, appointment, None


@role_required('patient')
def patient_billing_view(request):
    """Show only the logged-in patient's invoices along with total unpaid amount."""
    patient, _ = Patient.objects.get_or_create(user=request.user)
    invoices = (
        Billing.objects
        .filter(appointment__patient=patient)
        .select_related('appointment__doctor__user', 'appointment__doctor__specialization')
    )
    total_unpaid = (
        invoices.filter(payment_status=Billing.UNPAID)
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )

    return render(request, 'billing/patient_billing.html', {
        'invoices':     invoices,
        'total_unpaid': total_unpaid,
    })


@role_required('patient')
def pay_appointment_view(request, appointment_id):
    """
    Simulated payment gateway checkout for the owning patient.
      - Another patient, doctor, or admin gets 403.
      - Already-paid invoices redirect to the receipt.
      - Cancelled appointments or void/refunded invoices cannot be paid.
      - Amount always comes from the server Billing record (never from POST data).
      - Card/UPI/bank details have no HTML `name` attributes and are never read/logged.
    """
    _, appointment, error_response = _get_owned_appointment_or_403(request, appointment_id)
    if error_response is not None:
        return error_response

    if appointment.status == Appointment.CANCELLED:
        messages.error(request, 'Cancelled appointments cannot be paid.')
        return redirect('billing:patient_list')

    invoice, _ = Billing.objects.get_or_create(
        appointment=appointment,
        defaults={
            'amount': appointment.doctor.consultation_fee,
            'payment_status': Billing.UNPAID,
        },
    )

    if invoice.payment_status == Billing.PAID:
        return redirect('billing:receipt', appointment_id=appointment.pk)

    if invoice.payment_status in (Billing.VOID, Billing.REFUNDED):
        messages.error(
            request,
            f'This invoice is {invoice.get_payment_status_display().lower()} and cannot be paid.',
        )
        return redirect('billing:patient_list')

    if request.method == 'POST':
        payment_method = request.POST.get('payment_method', '').strip().lower()
        demo_outcome = request.POST.get('demo_outcome', '').strip().lower()

        if payment_method not in ONLINE_PAYMENT_METHODS:
            messages.error(request, 'Please select a valid payment method.')
        elif demo_outcome not in ('success', 'failure'):
            messages.error(request, 'Please select a valid demo outcome.')
        elif demo_outcome == 'failure':
            return redirect('billing:failed', appointment_id=appointment.pk)
        else:
            with transaction.atomic():
                locked_invoice = (
                    Billing.objects
                    .select_for_update()
                    .select_related('appointment')
                    .get(pk=invoice.pk)
                )
                if (
                    locked_invoice.appointment.status == Appointment.CANCELLED
                    or locked_invoice.payment_status in (Billing.VOID, Billing.REFUNDED)
                ):
                    messages.error(request, 'Cancelled, void, or refunded invoices cannot be paid.')
                    return redirect('billing:patient_list')

                if locked_invoice.payment_status == Billing.PAID:
                    messages.info(request, 'This invoice has already been paid.')
                    return redirect('billing:receipt', appointment_id=appointment.pk)

                locked_invoice.payment_status = Billing.PAID
                locked_invoice.payment_method = payment_method
                locked_invoice.transaction_id = _generate_transaction_id()
                locked_invoice.paid_at = timezone.now()
                locked_invoice.save(
                    update_fields=[
                        'payment_status',
                        'payment_method',
                        'transaction_id',
                        'paid_at',
                    ]
                )

            messages.success(request, 'Payment successful! Here is your receipt.')
            return redirect('billing:receipt', appointment_id=appointment.pk)

    return render(request, 'billing/checkout.html', {
        'appointment': appointment,
        'invoice':     invoice,
        'clinic_info': getattr(settings, 'CLINIC_INFO', {}),
    })


@role_required('patient')
def payment_receipt_view(request, appointment_id):
    """Show printable payment receipt for a paid invoice belonging to the logged-in patient."""
    _, appointment, error_response = _get_owned_appointment_or_403(request, appointment_id)
    if error_response is not None:
        return error_response

    invoice = Billing.objects.filter(appointment=appointment).first()
    if invoice is None or invoice.payment_status != Billing.PAID:
        if appointment.status == Appointment.CANCELLED or (
            invoice and invoice.payment_status in (Billing.VOID, Billing.REFUNDED)
        ):
            messages.error(request, 'No paid receipt is available for this appointment.')
            return redirect('billing:patient_list')
        return redirect('billing:pay', appointment_id=appointment.pk)

    return render(request, 'billing/receipt.html', {
        'appointment': appointment,
        'invoice':     invoice,
        'clinic_info': getattr(settings, 'CLINIC_INFO', {}),
    })


@role_required('patient')
def payment_failed_view(request, appointment_id):
    """Show simulated payment failure screen with retry and pay-at-clinic options."""
    _, appointment, error_response = _get_owned_appointment_or_403(request, appointment_id)
    if error_response is not None:
        return error_response

    invoice = Billing.objects.filter(appointment=appointment).first()
    if invoice and invoice.payment_status == Billing.PAID:
        return redirect('billing:receipt', appointment_id=appointment.pk)

    if appointment.status == Appointment.CANCELLED or (
        invoice and invoice.payment_status in (Billing.VOID, Billing.REFUNDED)
    ):
        messages.error(request, 'Cancelled, void, or refunded appointments cannot be paid.')
        return redirect('billing:patient_list')

    return render(request, 'billing/payment_failed.html', {
        'appointment': appointment,
        'invoice':     invoice,
        'clinic_info': getattr(settings, 'CLINIC_INFO', {}),
    })


@role_required('admin')
def admin_invoices_view(request):
    """Admin-only view listing all invoices with status filters and revenue/unpaid totals."""
    all_invoices = Billing.objects.select_related(
        'appointment__patient__user',
        'appointment__doctor__user',
        'appointment__doctor__specialization',
    )

    status_filter = request.GET.get('status', '').strip().lower()
    if status_filter in VALID_STATUS_FILTERS:
        invoices = all_invoices.filter(payment_status=status_filter)
    else:
        status_filter = ''
        invoices = all_invoices

    total_unpaid = (
        all_invoices.filter(payment_status=Billing.UNPAID)
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    total_revenue = (
        all_invoices.filter(payment_status=Billing.PAID)
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )

    return render(request, 'billing/admin_invoices.html', {
        'invoices':      invoices,
        'status_filter': status_filter,
        'total_unpaid':  total_unpaid,
        'total_revenue': total_revenue,
    })


@require_POST
@role_required('admin')
def mark_invoice_paid_view(request, pk):
    """Admin-only POST action to mark an unpaid billing record as paid via cash."""
    invoice = get_object_or_404(Billing, pk=pk)

    if invoice.payment_status == Billing.PAID:
        messages.info(request, f'Invoice #{invoice.pk} is already marked as paid.')
    elif invoice.payment_status in (Billing.VOID, Billing.REFUNDED):
        messages.error(
            request,
            f'Cannot mark a {invoice.get_payment_status_display().lower()} invoice as paid.',
        )
    else:
        invoice.payment_status = Billing.PAID
        invoice.payment_method = Billing.CASH
        invoice.paid_at = timezone.now()
        invoice.save(update_fields=['payment_status', 'payment_method', 'paid_at'])
        messages.success(request, f'Invoice #{invoice.pk} marked as paid (Cash).')

    redirect_url = reverse('billing:admin_list')
    status_filter = request.POST.get('status_filter', '').strip().lower()
    if status_filter in VALID_STATUS_FILTERS:
        redirect_url = f'{redirect_url}?status={status_filter}'
    return redirect(redirect_url)
