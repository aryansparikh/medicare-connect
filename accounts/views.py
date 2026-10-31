"""
accounts/views.py

Account-level views: registration, login redirect, per-role dashboards, logout.

role_required is now in accounts/decorators.py — import it from there in
other apps. It is re-exported here for backwards compatibility during
the transition period.
"""

from django.contrib import messages
from django.contrib.auth import login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordChangeForm
from django.shortcuts import render, redirect
from django.views.decorators.http import require_POST

from .decorators import role_required          # canonical location
from .forms import PatientRegistrationForm
from .models import User
from patients.models import Patient


# ─── Public registration ──────────────────────────────────────────────────────

def register_view(request):
    """
    Public registration — always creates a patient account.

    Security rules enforced here (server side):
      • user.role is hard-set to User.PATIENT — never read from POST.
      • A linked Patient profile is created in the same request.
      • age / gender come from the form but are written only to Patient,
        never to the User model.
    """
    if request.user.is_authenticated:
        return redirect('accounts:dashboard')

    if request.method == 'POST':
        form = PatientRegistrationForm(request.POST)
        if form.is_valid():
            # ── 1. Save the User, role enforced server-side ──
            user = form.save(commit=False)
            user.role       = User.PATIENT   # NEVER taken from the form
            user.contact_no = form.cleaned_data.get('contact_no', '')
            user.save()

            # ── 2. Create the linked Patient profile ──
            Patient.objects.create(
                user   = user,
                age    = form.cleaned_data.get('age') or None,
                gender = form.cleaned_data.get('gender', ''),
            )

            login(request, user)
            messages.success(request, 'Welcome! Your patient account has been created.')
            return redirect('accounts:dashboard')
    else:
        form = PatientRegistrationForm()

    return render(request, 'accounts/register.html', {'form': form})


# ─── Role-aware dashboard (single URL, different template per role) ───────────

@login_required
def dashboard_view(request):
    """
    Entry point at /accounts/dashboard/.
    Delegates to the role-specific dashboard view so URLs stay clean.
    """
    role = request.user.role
    if role == User.PATIENT:
        return patient_dashboard(request)
    elif role == User.DOCTOR:
        return doctor_dashboard(request)
    elif role == User.ADMIN:
        return admin_dashboard(request)
    return render(request, '403.html', status=403)


# ─── Per-role dashboards (each protected by role_required) ───────────────────

@role_required('patient')
def patient_dashboard(request):
    """Patient home — shows name, role, and placeholder action cards."""
    return render(request, 'accounts/dashboard_patient.html')


@role_required('doctor')
def doctor_dashboard(request):
    """Doctor home — shows name, role, and placeholder action cards."""
    return render(request, 'accounts/dashboard_doctor.html')


@role_required('admin')
def admin_dashboard(request):
    """Admin home — shows name, role, and placeholder action cards."""
    return render(request, 'accounts/dashboard_admin.html')


# ─── Logout ───────────────────────────────────────────────────────────────────

@require_POST
def logout_view(request):
    """
    POST-only logout. Adds a flash message before redirecting to login.
    POST requirement protects against logout-CSRF attacks.
    """
    logout(request)
    messages.success(request, 'You have been logged out.')
    return redirect('accounts:login')


# ─── Password Change ──────────────────────────────────────────────────────────

@login_required
def password_change_view(request):
    """
    Allows an authenticated user (such as a newly added doctor) to change password.
    Clears must_change_password flag upon successful change.
    """
    if request.method == 'POST':
        form = PasswordChangeForm(user=request.user, data=request.POST)
        if form.is_valid():
            user = form.save()
            update_session_auth_hash(request, user)  # Keep user logged in

            # Clear must_change_password flag if the user has a doctor profile
            if hasattr(user, 'doctor_profile'):
                user.doctor_profile.must_change_password = False
                user.doctor_profile.save()

            messages.success(request, 'Your password has been changed successfully.')
            return redirect('accounts:dashboard')
    else:
        form = PasswordChangeForm(user=request.user)

    return render(request, 'accounts/password_change.html', {'form': form})
