"""
appointments/admin.py

Register Appointment model in Django admin.
"""

from django.contrib import admin
from .models import Appointment


@admin.register(Appointment)
class AppointmentAdmin(admin.ModelAdmin):
    list_display  = ('appt_date', 'time_slot', 'doctor', 'patient', 'status', 'created_at')
    list_filter   = ('status', 'appt_date', 'doctor')
    search_fields = (
        'patient__user__username',
        'patient__user__first_name',
        'patient__user__last_name',
        'doctor__user__username',
        'doctor__user__first_name',
        'doctor__user__last_name',
    )
    ordering = ('-appt_date', 'time_slot')
