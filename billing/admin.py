"""
billing/admin.py

Register the Billing model in Django admin.
"""

from django.contrib import admin
from .models import Billing


@admin.register(Billing)
class BillingAdmin(admin.ModelAdmin):
    list_display  = (
        'id',
        'appointment',
        'amount',
        'payment_status',
        'payment_method',
        'transaction_id',
        'paid_at',
        'generated_on',
    )
    list_filter   = ('payment_status', 'payment_method', 'generated_on', 'paid_at')
    search_fields = (
        'appointment__patient__user__username',
        'appointment__patient__user__first_name',
        'appointment__patient__user__last_name',
        'appointment__doctor__user__username',
        'transaction_id',
    )
    ordering = ('-generated_on',)
