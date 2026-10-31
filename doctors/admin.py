"""
doctors/admin.py

Register all doctors-app models with Django admin.
"""

from django.contrib import admin
from .models import Specialization, Doctor, Availability


@admin.register(Specialization)
class SpecializationAdmin(admin.ModelAdmin):
    list_display  = ('name',)
    search_fields = ('name',)


@admin.register(Doctor)
class DoctorAdmin(admin.ModelAdmin):
    list_display   = ('user', 'specialization', 'consultation_fee',
                      'experience_years', 'is_head_doctor', 'must_change_password')
    list_filter    = ('specialization', 'is_head_doctor')
    search_fields  = ('user__username', 'user__first_name', 'user__last_name')
    raw_id_fields  = ('user',)


@admin.register(Availability)
class AvailabilityAdmin(admin.ModelAdmin):
    list_display  = ('doctor', 'get_day_of_week_display', 'start_time', 'end_time')
    list_filter   = ('day_of_week', 'doctor')
    search_fields = ('doctor__user__username',)
