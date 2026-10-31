"""
patients/admin.py

Register the Patient model with Django admin so admins can
view and edit patient profiles from /admin/.
"""

from django.contrib import admin
from .models import Patient


@admin.register(Patient)
class PatientAdmin(admin.ModelAdmin):
    list_display  = ('user', 'age', 'gender')
    search_fields = ('user__username', 'user__email', 'user__first_name', 'user__last_name')
    list_filter   = ('gender',)
