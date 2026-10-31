"""
doctors/views.py

Views for the doctors app:

  add_doctor_view      — head doctor or admin creates a new doctor account.
  doctor_profile_view  — a doctor views/edits their own profile.
  availability_view    — a doctor manages their weekly availability blocks.
  delete_availability  — removes a specific availability slot (POST only).
  doctor_list_view     — patients browse all doctors, filtered by specialization.
"""

import secrets
import string

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.db import transaction
from django.shortcuts import render, redirect, get_object_or_404
from django.views.decorators.http import require_POST

from accounts.decorators import role_required
from .forms import AddDoctorForm, DoctorProfileForm, AvailabilityForm
from .models import Doctor, Availability, Specialization

User = get_user_model()


# ── Helper: is the logged-in doctor the head doctor? ─────────────────────────

def _is_head_doctor_or_admin(user):
    """Return True if user is admin, or a doctor with is_head_doctor=True."""
    if user.role == 'admin':
        return True
    if user.role == 'doctor':
        try:
            return user.doctor_profile.is_head_doctor
        except Doctor.DoesNotExist:
            return False
    return False


# ── Add Doctor ────────────────────────────────────────────────────────────────

@role_required('doctor', 'admin')
def add_doctor_view(request):
    """
    Create a new doctor account with a temporary password.

    Access:  head doctor (is_head_doctor=True) or admin.
    A regular (non-head) doctor gets a 403 even though they have role='doctor'.
    """
    # Additional server-side check beyond the role_required decorator
    if not _is_head_doctor_or_admin(request.user):
        return render(request, '403.html', status=403)

    if request.method == 'POST':
        form = AddDoctorForm(request.POST)
        if form.is_valid():
            cd = form.cleaned_data

            # Generate a random temporary password
            alphabet = string.ascii_letters + string.digits
            temp_password = ''.join(secrets.choice(alphabet) for _ in range(10))

            with transaction.atomic():
                # Create the User — role is ALWAYS 'doctor', set server-side
                user = User.objects.create_user(
                    username   = cd['username'],
                    password   = temp_password,
                    first_name = cd['first_name'],
                    last_name  = cd['last_name'],
                    email      = cd['email'],
                    contact_no = cd.get('contact_no', ''),
                    role       = User.DOCTOR,       # never 'admin', never from form
                )

                # Create the Doctor profile — is_head_doctor is always False
                doctor = Doctor.objects.create(
                    user             = user,
                    specialization   = cd['specialization'],
                    qualification    = cd['qualification'],
                    consultation_fee = cd['consultation_fee'],
                    experience_years = cd['experience_years'],
                    is_head_doctor   = False,   # new doctors are NEVER head doctors
                    must_change_password = True,  # force change on first login
                )

            messages.success(
                request,
                f"{doctor.display_name} created. "
                f"Temporary password: {temp_password}  "
                f"(share this privately — it will not be shown again)."
            )
            return redirect('doctors:add_doctor')
    else:
        form = AddDoctorForm()

    return render(request, 'doctors/add_doctor.html', {'form': form})


# ── Doctor profile ────────────────────────────────────────────────────────────

@role_required('doctor')
def doctor_profile_view(request):
    """A doctor edits their own qualification, fee, and experience."""
    doctor = get_object_or_404(Doctor, user=request.user)

    if request.method == 'POST':
        form = DoctorProfileForm(request.POST, instance=doctor)
        if form.is_valid():
            form.save()
            messages.success(request, 'Profile updated successfully.')
            return redirect('doctors:profile')
    else:
        form = DoctorProfileForm(instance=doctor)

    return render(request, 'doctors/profile.html', {'form': form, 'doctor': doctor})


# ── Availability ──────────────────────────────────────────────────────────────

@role_required('doctor')
def availability_view(request):
    """
    Show all availability slots for the logged-in doctor.
    Handle POST to add a new slot.
    """
    doctor = get_object_or_404(Doctor, user=request.user)
    slots  = doctor.availability_slots.all()   # ordered by day + start_time

    if request.method == 'POST':
        form = AvailabilityForm(request.POST, doctor=doctor)
        if form.is_valid():
            slot = form.save(commit=False)
            slot.doctor = doctor
            slot.save()
            messages.success(request, 'Availability slot added.')
            return redirect('doctors:availability')
    else:
        form = AvailabilityForm(doctor=doctor)

    return render(request, 'doctors/availability.html', {
        'form':   form,
        'slots':  slots,
        'doctor': doctor,
    })


@require_POST
@role_required('doctor')
def delete_availability(request, pk):
    """Delete one of the logged-in doctor's availability slots."""
    doctor = get_object_or_404(Doctor, user=request.user)
    slot   = get_object_or_404(Availability, pk=pk, doctor=doctor)
    slot.delete()
    messages.success(request, 'Availability slot removed.')
    return redirect('doctors:availability')


# ── Doctor list (for patients) ────────────────────────────────────────────────

@role_required('patient', 'admin', 'doctor')
def doctor_list_view(request):
    """
    Show all doctors. Patients use this to pick a doctor for booking.
    Can be filtered by specialization via ?specialization=<id>.
    """
    specializations = Specialization.objects.all()
    doctors = Doctor.objects.select_related('user', 'specialization').all()

    spec_id = request.GET.get('specialization')
    selected_spec = None
    if spec_id:
        try:
            selected_spec = Specialization.objects.get(pk=int(spec_id))
            doctors = doctors.filter(specialization=selected_spec)
        except (Specialization.DoesNotExist, ValueError):
            pass  # ignore bad query-string values

    return render(request, 'doctors/doctor_list.html', {
        'doctors':         doctors,
        'specializations': specializations,
        'selected_spec':   selected_spec,
    })
