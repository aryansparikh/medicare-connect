"""
billing/views.py

Mission 4 & Mission 8A views:
  - patient_billing_view   : patient sees only their own invoices + total unpaid
  - admin_invoices_view    : admin sees all invoices, filterable by status
  - mark_invoice_paid_view : admin marks an unpaid invoice paid via cash (POST only)
"""

from decimal import Decimal

from django.contrib import messages
from django.db.models import Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.decorators import role_required
from patients.models import Patient
from .models import Billing

VALID_STATUS_FILTERS = (
    Billing.UNPAID,
    Billing.PAID,
    Billing.REFUNDED,
    Billing.VOID,
)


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
