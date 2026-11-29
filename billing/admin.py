"""
billing/admin.py

Register the Billing model in Django admin.
"""

from django.contrib import admin
from .models import Billing


@admin.register(Billing)
class BillingAdmin(admin.ModelAdmin):
    list_display  = ('id', 'appointment', 'amount', 'payment_status', 'generated_on')
    list_filter   = ('payment_status', 'generated_on')
    search_fields = (
        'appointment__patient__user__username',
        'appointment__patient__user__first_name',
        'appointment__patient__user__last_name',
        'appointment__doctor__user__username',
    )
    ordering = ('-generated_on',)
