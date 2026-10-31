"""
accounts/admin.py

Register the custom User model with Django's admin site.
We extend UserAdmin so password hashing still works correctly.
"""

from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import User


@admin.register(User)
class CustomUserAdmin(UserAdmin):
    # Add our custom fields to the admin display
    list_display  = ('username', 'email', 'role', 'contact_no', 'is_staff')
    list_filter   = ('role', 'is_staff', 'is_active')
    search_fields = ('username', 'email', 'contact_no')

    # Add role and contact_no to the detail view fieldsets
    fieldsets = UserAdmin.fieldsets + (
        ('MediCare Connect', {'fields': ('role', 'contact_no')}),
    )
    add_fieldsets = UserAdmin.add_fieldsets + (
        ('MediCare Connect', {'fields': ('role', 'contact_no')}),
    )
