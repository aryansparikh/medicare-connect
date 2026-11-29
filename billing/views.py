"""
billing/views.py

Mission 4 views:
  - patient_billing_view   : patient sees only their own invoices + total unpaid
  - admin_invoices_view    : admin sees all invoices, filterable by paid/unpaid
  - mark_invoice_paid_view : admin marks an invoice as paid (POST only)
"""

from decimal import Decimal

from django.contrib import messages
from django.db.models import Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from accounts.decorators import role_required
from patients.models import Patient
from .models import Billing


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
    """Admin-only view listing all invoices with paid/unpaid filters."""
    all_invoices = Billing.objects.select_related(
        'appointment__patient__user',
        'appointment__doctor__user',
        'appointment__doctor__specialization',
    )

    status_filter = request.GET.get('status', '').strip().lower()
    if status_filter in (Billing.PAID, Billing.UNPAID):
        invoices = all_invoices.filter(payment_status=status_filter)
    else:
        status_filter = ''
        invoices = all_invoices

    total_unpaid = (
        all_invoices.filter(payment_status=Billing.UNPAID)
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )

    return render(request, 'billing/admin_invoices.html', {
        'invoices':      invoices,
        'status_filter': status_filter,
        'total_unpaid':  total_unpaid,
    })


@require_POST
@role_required('admin')
def mark_invoice_paid_view(request, pk):
    """Admin-only POST action to mark a billing record as paid."""
    invoice = get_object_or_404(Billing, pk=pk)

    if invoice.payment_status == Billing.PAID:
        messages.info(request, f'Invoice #{invoice.pk} is already marked as paid.')
    else:
        invoice.payment_status = Billing.PAID
        invoice.save(update_fields=['payment_status'])
        messages.success(request, f'Invoice #{invoice.pk} marked as paid.')

    redirect_url = reverse('billing:admin_list')
    status_filter = request.POST.get('status_filter', '').strip().lower()
    if status_filter in (Billing.PAID, Billing.UNPAID):
        redirect_url = f'{redirect_url}?status={status_filter}'
    return redirect(redirect_url)
