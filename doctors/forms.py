"""
doctors/forms.py

Forms for the doctors app:

  AddDoctorForm     — used by head doctor / admin to create a new doctor account.
  DoctorProfileForm — doctor edits their own qualification, fee, experience.
  AvailabilityForm  — doctor adds a weekly availability block.
"""

import secrets
import string

from django import forms
from django.contrib.auth import get_user_model

from .models import Doctor, Availability, Specialization, strip_dr_prefix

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
    password   = forms.CharField(
        widget=forms.PasswordInput,
        min_length=6,
        label='Temporary Password',
        help_text='Initial password for the doctor (they must change it on first login).',
    )
    confirm_password = forms.CharField(
        widget=forms.PasswordInput,
        min_length=6,
        label='Confirm Temporary Password',
    )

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
        # Strip leading "Dr." or "Dr" so the name is saved without the prefix
        first_name = strip_dr_prefix(self.cleaned_data.get('first_name', ''))
        if not first_name:
            raise forms.ValidationError('Please enter a valid first name.')
        return first_name

    def clean_last_name(self):
        last_name = strip_dr_prefix(self.cleaned_data.get('last_name', ''))
        if not last_name:
            raise forms.ValidationError('Please enter a valid last name.')
        return last_name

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

    def clean(self):
        cleaned_data = super().clean()
        p1 = cleaned_data.get('password')
        p2 = cleaned_data.get('confirm_password')
        if p1 and p2 and p1 != p2:
            self.add_error('confirm_password', 'Passwords do not match.')
        return cleaned_data


# ── Doctor profile edit ───────────────────────────────────────────────────────

class DoctorProfileForm(forms.ModelForm):
    """
    Lets a doctor view/edit their qualification, consultation fee, and experience.
    Specialization, user, is_head_doctor, and must_change_password are not editable here.
    """

    class Meta:
        model  = Doctor
        fields = ['qualification', 'consultation_fee', 'experience_years']
        widgets = {
            'consultation_fee': forms.NumberInput(attrs={'min': '0', 'step': '0.01'}),
            'experience_years': forms.NumberInput(attrs={'min': '0'}),
        }
        labels = {
            'consultation_fee': 'Consultation fee (₹)',
            'experience_years': 'Experience (years)',
        }

    def clean_consultation_fee(self):
        fee = self.cleaned_data.get('consultation_fee')
        if fee is not None and fee < 0:
            raise forms.ValidationError('Consultation fee cannot be negative.')
        return fee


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
            'start_time': forms.TimeInput(attrs={'type': 'time'}, format='%H:%M'),
            'end_time':   forms.TimeInput(attrs={'type': 'time'}, format='%H:%M'),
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
            if self.instance and self.instance.pk:
                existing_slots = existing_slots.exclude(pk=self.instance.pk)
            # Overlap formula: new_start < existing_end AND new_end > existing_start
            for slot in existing_slots:
                if start < slot.end_time and end > slot.start_time:
                    raise forms.ValidationError(
                        f'This range overlaps with an existing slot: '
                        f'{slot.start_time:%H:%M}–{slot.end_time:%H:%M}.'
                    )

        return cleaned_data
