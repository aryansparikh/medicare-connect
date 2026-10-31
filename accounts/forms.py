"""
accounts/forms.py

Forms for the accounts app.

PatientRegistrationForm
  - Collects all fields needed to create a User + linked Patient profile.
  - Does NOT include 'role' — the server always sets it to 'patient'.
  - age and gender belong to the Patient model; the view splits them out.
"""

from django import forms
from django.contrib.auth.forms import UserCreationForm

from .models import User


class PatientRegistrationForm(UserCreationForm):
    """
    Registration form for new patients.
    Fields rendered on the page:
      username, first_name, last_name, email, contact_no,
      age, gender, password1, password2
    The view will:
      1. Save the User with role='patient'.
      2. Create a Patient profile using age and gender.
    """

    first_name = forms.CharField(max_length=50, required=True,  label='First name')
    last_name  = forms.CharField(max_length=50, required=True,  label='Last name')
    email      = forms.EmailField(required=True, label='Email address')

    contact_no = forms.CharField(
        max_length=15,
        required=False,
        label='Phone number',
        help_text='Optional',
    )

    age = forms.IntegerField(
        min_value=0,
        max_value=120,
        required=False,
        label='Age',
    )

    GENDER_CHOICES = [
        ('', '-- Select --'),
        ('M', 'Male'),
        ('F', 'Female'),
        ('O', 'Other'),
    ]
    gender = forms.ChoiceField(
        choices=GENDER_CHOICES,
        required=False,
        label='Gender',
    )

    class Meta:
        model  = User
        # role is intentionally absent — the server enforces it
        fields = [
            'username', 'first_name', 'last_name', 'email',
            'contact_no', 'age', 'gender',
            'password1', 'password2',
        ]
