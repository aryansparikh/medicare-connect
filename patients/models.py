"""
patients/models.py

Patient profile — one-to-one with the custom User model.
Created automatically when a user registers on the public registration page.
"""

from django.db import models
from django.db.models.signals import post_delete
from django.conf import settings

from accounts.models import delete_profile_user


class Patient(models.Model):
    """
    Stores medical profile information for a patient user.
    The linked User holds credentials (username, password, email, contact_no).
    """

    GENDER_CHOICES = [
        ('M', 'Male'),
        ('F', 'Female'),
        ('O', 'Other'),
    ]

    # One-to-one link to the custom User model
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='patient_profile',
    )

    age = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        help_text='Age in years',
    )

    gender = models.CharField(
        max_length=1,
        choices=GENDER_CHOICES,
        blank=True,
    )

    address = models.TextField(
        blank=True,
        help_text='Home address',
    )

    medical_history = models.TextField(
        blank=True,
        help_text='Past illnesses, surgeries, allergies, current medications, etc.',
    )

    def __str__(self):
        return f'Patient: {self.user.get_full_name() or self.user.username}'


# Deleting a Patient profile (e.g. via Django admin) also removes its User account
post_delete.connect(delete_profile_user, sender=Patient)
