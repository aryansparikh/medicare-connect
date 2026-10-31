"""
doctors/models.py

Three models for the doctors app:

  Specialization  — a medical specialty (e.g. Cardiologist).
  Doctor          — extends a User with professional details.
  Availability    — weekly time blocks during which a doctor is reachable.
"""

import re

from django.conf import settings
from django.db import models


# ── Specialization ────────────────────────────────────────────────────────────

class Specialization(models.Model):
    """A medical specialty.  Seeded via data migration 0002."""
    name = models.CharField(max_length=100, unique=True)

    def __str__(self):
        return self.name

    class Meta:
        ordering = ['name']


# ── Doctor ────────────────────────────────────────────────────────────────────

class Doctor(models.Model):
    """
    Professional profile for a doctor user.
    Created by the head doctor or an admin — never via public registration.
    """

    # One-to-one link to our custom User model
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='doctor_profile',
    )

    specialization = models.ForeignKey(
        Specialization,
        on_delete=models.PROTECT,      # prevent deleting a specialty that has doctors
        related_name='doctors',
    )

    qualification = models.CharField(
        max_length=200,
        help_text='E.g. MBBS, MD, MS',
    )

    consultation_fee = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        help_text='Fee in INR',
    )

    experience_years = models.PositiveSmallIntegerField(
        default=0,
        help_text='Years of clinical experience',
    )

    # True only for the single head doctor (created via management command)
    is_head_doctor = models.BooleanField(default=False)

    # Set True when the account is first created so the doctor is forced to
    # change the temporary password on their first login.
    must_change_password = models.BooleanField(default=False)

    @property
    def display_name(self):
        """
        Returns "Dr. " plus the doctor's full name.
        Only adds "Dr. " if the name does not already start with "Dr"
        (case-insensitive, with or without a full stop).
        """
        full_name = (self.user.get_full_name() or self.user.username).strip()
        match = re.match(r'^dr\.?\s*', full_name, flags=re.IGNORECASE)
        if match and match.group(0):
            remainder = full_name[match.end():].strip()
            return f"Dr. {remainder}" if remainder else "Dr."
        return f"Dr. {full_name}"

    def __str__(self):
        return f'{self.display_name} ({self.specialization})'

    class Meta:
        ordering = ['user__last_name', 'user__first_name']


# ── Availability ──────────────────────────────────────────────────────────────

class Availability(models.Model):
    """
    A weekly recurring time block when a doctor is available.
    E.g. "Monday 09:00 – 13:00".
    Appointment slots (30 min each) are generated from these blocks.
    """

    DAY_CHOICES = [
        (0, 'Monday'),
        (1, 'Tuesday'),
        (2, 'Wednesday'),
        (3, 'Thursday'),
        (4, 'Friday'),
        (5, 'Saturday'),
        (6, 'Sunday'),
    ]

    doctor = models.ForeignKey(
        Doctor,
        on_delete=models.CASCADE,
        related_name='availability_slots',
    )

    day_of_week = models.PositiveSmallIntegerField(choices=DAY_CHOICES)
    start_time  = models.TimeField()
    end_time    = models.TimeField()

    def __str__(self):
        return (
            f'{self.get_day_of_week_display()} '
            f'{self.start_time:%H:%M}–{self.end_time:%H:%M} '
            f'({self.doctor})'
        )

    class Meta:
        ordering = ['day_of_week', 'start_time']
        # A doctor cannot have two identical rows for the same day+time
        constraints = [
            models.UniqueConstraint(
                fields=['doctor', 'day_of_week', 'start_time'],
                name='unique_doctor_day_start',
            )
        ]
