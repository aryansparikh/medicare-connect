"""
accounts/models.py

Custom User model that extends Django's AbstractUser.
We add two extra fields:
  - role       : one of 'patient', 'doctor', or 'admin'
  - contact_no : a simple phone-number string

AUTH_USER_MODEL must be set to 'accounts.User' in settings.py
BEFORE the very first migration. Changing it later requires wiping
the whole database.
"""

from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    """Extended user with a role and contact number."""

    # ---- role choices ----
    PATIENT = 'patient'
    DOCTOR  = 'doctor'
    ADMIN   = 'admin'

    ROLE_CHOICES = [
        (PATIENT, 'Patient'),
        (DOCTOR,  'Doctor'),
        (ADMIN,   'Admin'),
    ]

    role = models.CharField(
        max_length=10,
        choices=ROLE_CHOICES,
        default=PATIENT,   # public registration always produces patients
    )

    contact_no = models.CharField(
        max_length=15,
        blank=True,
        null=True,
        help_text='Mobile or landline number',
    )

    # ---- helper properties (used in templates and views) ----

    @property
    def is_patient(self):
        return self.role == self.PATIENT

    @property
    def is_doctor(self):
        return self.role == self.DOCTOR

    @property
    def is_admin(self):
        return self.role == self.ADMIN

    def __str__(self):
        return f'{self.username} ({self.get_role_display()})'


def delete_profile_user(sender, instance, using, origin, **kwargs):
    """
    Delete the linked User when a Doctor or Patient profile is deleted directly
    (e.g. from Django admin) so the username and email are freed up.
    Skip if the deletion already originated from User.
    """
    if isinstance(origin, User) or (
        isinstance(origin, models.QuerySet) and origin.model is User
    ):
        return
    if instance.user_id:
        User.objects.using(using).filter(pk=instance.user_id).delete()
