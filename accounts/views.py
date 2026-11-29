"""
accounts/views.py

Account-level views: registration, login redirect, per-role dashboards, logout.

role_required is now in accounts/decorators.py — import it from there in
other apps. It is re-exported here for backwards compatibility during
the transition period.
"""

from decimal import Decimal
from django.contrib import messages
from django.contrib.auth import login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordChangeForm
from django.db.models import Q, Sum
from django.shortcuts import render, redirect, get_object_or_404
from django.utils import timezone
from django.views.decorators.http import require_POST

from .decorators import role_required          # canonical location
from .forms import PatientRegistrationForm
from .models import User
from appointments.models import Appointment
from billing.models import Billing
from doctors.models import Doctor
from patients.models import Patient
from prediction.models import SymptomRecord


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
            # Save User (form sets role=PATIENT internally as well)
            user = form.save(commit=False)
            user.role = User.PATIENT           # redundant safeguard
            user.contact_no = form.cleaned_data.get('contact_no', '')
            user.save()

            # Create the linked Patient profile
            Patient.objects.create(
                user=user,
                age=form.cleaned_data.get('age'),
                gender=form.cleaned_data.get('gender', ''),
            )

            # Auto-login after registration
            login(request, user)
            messages.success(request, 'Welcome! Your patient account has been created.')
            return redirect('accounts:dashboard')
    else:
        form = PatientRegistrationForm()

    return render(request, 'accounts/register.html', {'form': form})


# ─── Unified dashboard entry point ───────────────────────────────────────────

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
    """
    Patient dashboard (Mission 6A):
      - next scheduled appointment
      - number of symptom checks
      - number of unpaid invoices
      - quick links to book an appointment, the symptom checker, and billing
    """
    patient = getattr(request.user, 'patient_profile', None)
    if not patient:
        patient, _ = Patient.objects.get_or_create(user=request.user)

    now = timezone.localtime(timezone.now())
    upcoming_filter = Q(appt_date__gt=now.date()) | Q(
        appt_date=now.date(), time_slot__gte=now.time()
    )

    next_appointment = (
        Appointment.objects.filter(
            patient=patient,
            status=Appointment.SCHEDULED,
        )
        .filter(upcoming_filter)
        .select_related('doctor__user', 'doctor__specialization')
        .order_by('appt_date', 'time_slot')
        .first()
    )

    symptom_checks_count = SymptomRecord.objects.filter(patient=patient).count()
    unpaid_invoices_count = Billing.objects.filter(
        appointment__patient=patient,
        payment_status='unpaid',
    ).count()

    context = {
        'patient': patient,
        'next_appointment': next_appointment,
        'symptom_checks_count': symptom_checks_count,
        'symptom_checks': symptom_checks_count,
        'unpaid_invoices_count': unpaid_invoices_count,
        'unpaid_invoices': unpaid_invoices_count,
    }
    return render(request, 'accounts/dashboard_patient.html', context)


@role_required('doctor')
def doctor_dashboard(request):
    """
    Doctor dashboard (Mission 6A):
      - today's appointments
      - count of upcoming appointments
      - quick links to appointments, availability, and profile
    """
    doctor = getattr(request.user, 'doctor_profile', None)
    now = timezone.localtime(timezone.now())
    today = now.date()

    if doctor:
        today_appointments = (
            Appointment.objects.filter(
                doctor=doctor,
                appt_date=today,
            )
            .select_related('patient__user')
            .order_by('time_slot')
        )
        upcoming_filter = Q(appt_date__gt=today) | Q(
            appt_date=today, time_slot__gte=now.time()
        )
        upcoming_appointments_count = (
            Appointment.objects.filter(
                doctor=doctor,
                status=Appointment.SCHEDULED,
            )
            .filter(upcoming_filter)
            .count()
        )
    else:
        today_appointments = Appointment.objects.none()
        upcoming_appointments_count = 0

    context = {
        'doctor': doctor,
        'today_appointments': today_appointments,
        'today_appointments_count': today_appointments.count(),
        'upcoming_appointments_count': upcoming_appointments_count,
        'upcoming_count': upcoming_appointments_count,
    }
    return render(request, 'accounts/dashboard_doctor.html', context)


@role_required('admin')
def admin_dashboard(request):
    """
    Admin dashboard (Mission 6A):
      - total patients
      - total doctors
      - appointments today
      - revenue (sum of paid invoices)
      - unpaid invoice count
      - table of the 10 most recent appointments
    """
    now = timezone.localtime(timezone.now())
    today = now.date()

    total_patients = Patient.objects.count()
    total_doctors = Doctor.objects.count()
    appointments_today = Appointment.objects.filter(appt_date=today).count()

    revenue_aggregate = Billing.objects.filter(payment_status='paid').aggregate(total=Sum('amount'))
    revenue = revenue_aggregate['total'] or Decimal('0.00')

    unpaid_invoice_count = Billing.objects.filter(payment_status='unpaid').count()

    recent_appointments = (
        Appointment.objects.select_related(
            'patient__user',
            'doctor__user',
            'doctor__specialization',
            'billing',
        )
        .order_by('-created_at', '-id')[:10]
    )

    context = {
        'total_patients': total_patients,
        'total_doctors': total_doctors,
        'appointments_today': appointments_today,
        'revenue': revenue,
        'unpaid_invoice_count': unpaid_invoice_count,
        'unpaid_invoices_count': unpaid_invoice_count,
        'recent_appointments': recent_appointments,
    }
    return render(request, 'accounts/dashboard_admin.html', context)


# ─── Logout ───────────────────────────────────────────────────────────────────

@require_POST
def logout_view(request):
    """
    POST-only logout. Adds a flash message before redirecting to login.
    POST requirement protects against logout-CSRF attacks.
    """
    logout(request)
    messages.info(request, 'You have been logged out successfully.')
    return redirect('accounts:login')


# ─── Password Change (Mission 2A) ─────────────────────────────────────────────

@login_required
def password_change_view(request):
    """
    Allows any authenticated user to change their password.
    Clears must_change_password flag upon successful change.
    """
    if request.method == 'POST':
        form = PasswordChangeForm(user=request.user, data=request.POST)
        if form.is_valid():
            user = form.save()
            update_session_auth_hash(request, user)  # Keep user logged in
            if hasattr(user, 'doctor_profile'):
                user.doctor_profile.must_change_password = False
                user.doctor_profile.save(update_fields=['must_change_password'])
            messages.success(request, 'Your password has been changed successfully.')
            return redirect('accounts:dashboard')
    else:
        form = PasswordChangeForm(user=request.user)

    return render(request, 'accounts/password_change.html', {'form': form})
