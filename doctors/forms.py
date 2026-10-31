"""
doctors/forms.py

Forms for the doctors app:

  AddDoctorForm     — used by head doctor / admin to create a new doctor account.
  DoctorProfileForm — doctor edits their own qualification, fee, experience.
  AvailabilityForm  — doctor adds a weekly availability block.
"""

import re
import secrets
import string

from django import forms
from django.contrib.auth import get_user_model

from .models import Doctor, Availability, Specialization

User = get_user_model()


# ── Helper ────────────────────────────────────────────────────────────────────

def generate_temp_password(length=10):
    """Return a random alphanumeric temporary password."""
    alphabet = string.ascii_letters + string.digits
    return ''.join(secrets.choice(alphabet) for _ in range(length))


# ── Add Doctor form ───────────────────────────────────────────────────────────

class AddDoctorForm(forms.Form):
    """
    Form shown on the 'Add Doctor' page (head doctor or admin only).
    Creates a new User + Doctor profile.

    Security: role is NEVER a field here. The view always sets role='doctor'
    and is_head_doctor=False.
    """

    # ── User fields ──
    username   = forms.CharField(max_length=150, label='Username')
    first_name = forms.CharField(max_length=50,  label='First name')
    last_name  = forms.CharField(max_length=50,  label='Last name')
    email      = forms.EmailField(label='Email address')
    contact_no = forms.CharField(max_length=15, required=False, label='Phone number')

    # ── Doctor profile fields ──
    specialization  = forms.ModelChoiceField(
        queryset=Specialization.objects.all(),
        label='Specialization',
    )
    qualification   = forms.CharField(max_length=200, label='Qualification',
                                      help_text='E.g. MBBS, MD')
    consultation_fee = forms.DecimalField(max_digits=8, decimal_places=2,
                                          label='Consultation fee (₹)')
    experience_years = forms.IntegerField(min_value=0, initial=0,
                                          label='Experience (years)')

    def clean_first_name(self):
        first_name = self.cleaned_data.get('first_name', '').strip()
        # Strip leading "Dr." or "Dr" so the name is saved without the prefix
        return re.sub(r'^dr\.?\s*', '', first_name, flags=re.IGNORECASE).strip()

    def clean_last_name(self):
        last_name = self.cleaned_data.get('last_name', '').strip()
        return re.sub(r'^dr\.?\s*', '', last_name, flags=re.IGNORECASE).strip()

    def clean_username(self):
        username = self.cleaned_data['username']
        if User.objects.filter(username=username).exists():
            raise forms.ValidationError('A user with that username already exists.')
        return username

    def clean_email(self):
        email = self.cleaned_data['email']
        if User.objects.filter(email=email).exists():
            raise forms.ValidationError('A user with that email already exists.')
        return email


# ── Doctor profile edit ───────────────────────────────────────────────────────

class DoctorProfileForm(forms.ModelForm):
    """
    Lets a doctor edit their professional details.
    Excludes: user, is_head_doctor, must_change_password (not editable by doctor).
    """

    class Meta:
        model  = Doctor
        fields = ['specialization', 'qualification', 'consultation_fee', 'experience_years']
        labels = {
            'consultation_fee': 'Consultation fee (₹)',
            'experience_years': 'Experience (years)',
        }


# ── Availability form ─────────────────────────────────────────────────────────

class AvailabilityForm(forms.ModelForm):
    """
    Adds a weekly availability block for the logged-in doctor.
    Validates that end > start and that the block doesn't overlap
    any existing block for the same day.
    """

    class Meta:
        model  = Availability
        fields = ['day_of_week', 'start_time', 'end_time']
        widgets = {
            'start_time': forms.TimeInput(attrs={'type': 'time'}),
            'end_time':   forms.TimeInput(attrs={'type': 'time'}),
        }
        labels = {
            'day_of_week': 'Day',
            'start_time':  'From',
            'end_time':    'To',
        }

    def __init__(self, *args, doctor=None, **kwargs):
        super().__init__(*args, **kwargs)
        # The view passes the doctor so we can check overlaps
        self.doctor = doctor

    def clean(self):
        cleaned_data = super().clean()
        start = cleaned_data.get('start_time')
        end   = cleaned_data.get('end_time')
        day   = cleaned_data.get('day_of_week')

        # ── Rule 1: end must be strictly after start ──
        if start and end and end <= start:
            raise forms.ValidationError('End time must be after start time.')

        # ── Rule 2: no overlapping blocks on the same day ──
        if self.doctor and start and end and day is not None:
            existing_slots = Availability.objects.filter(
                doctor=self.doctor,
                day_of_week=day,
            )
            # Overlap formula: new_start < existing_end AND new_end > existing_start
            for slot in existing_slots:
                if start < slot.end_time and end > slot.start_time:
                    raise forms.ValidationError(
                        f'This range overlaps with an existing slot: '
                        f'{slot.start_time:%H:%M}–{slot.end_time:%H:%M}.'
                    )

        return cleaned_data
