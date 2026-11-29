"""
accounts/views.py

Account-level views: registration, login redirect, per-role dashboards, logout.

role_required is now in accounts/decorators.py — import it from there in
other apps. It is re-exported here for backwards compatibility during
the transition period.
"""

from decimal import Decimal
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordChangeForm
from django.db.models import Count, Q, Sum
from django.shortcuts import render, redirect, get_object_or_404
from django.utils import timezone
from django.views.decorators.http import require_POST

from .decorators import role_required          # canonical location
from .forms import PatientRegistrationForm
from .health_tips import (
    HEALTH_TIPS,
    HEALTH_DISCLAIMER,
    WARNING_SIGNS,
    get_tip_of_the_day,
)
from .models import User
from appointments.models import Appointment
from billing.models import Billing
from doctors.models import Doctor, Specialization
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
    Patient dashboard (Missions 6A & 7A):
      - 3 summary cards (Next Appointment, Symptom Checks, Unpaid Invoices)
      - Order of added sections:
        a) Upcoming appointments: next 3 scheduled appointments
        b) Health tip of the day: changes with calendar day, with link to see all
        c) Know the warning signs: Heart attack & Stroke (FAST) + emergency red strip
        d) About our clinic: clinic details from settings.CLINIC_INFO & department counts
        e) Our doctors: active doctors with specialization, details, and Book button
    """
    patient = getattr(request.user, 'patient_profile', None)
    if not patient:
        patient, _ = Patient.objects.get_or_create(user=request.user)

    now = timezone.localtime(timezone.now())
    upcoming_filter = Q(appt_date__gt=now.date()) | Q(
        appt_date=now.date(), time_slot__gte=now.time()
    )

    # Patient's next 3 upcoming scheduled appointments
    upcoming_appointments = (
        Appointment.objects.filter(
            patient=patient,
            status=Appointment.SCHEDULED,
        )
        .filter(upcoming_filter)
        .select_related('doctor__user', 'doctor__specialization')
        .order_by('appt_date', 'time_slot')[:3]
    )
    next_appointment = upcoming_appointments[0] if upcoming_appointments else None

    symptom_checks_count = SymptomRecord.objects.filter(patient=patient).count()
    unpaid_invoices_count = Billing.objects.filter(
        appointment__patient=patient,
        payment_status='unpaid',
    ).count()

    # Health tip of the day
    tip_of_the_day = get_tip_of_the_day(now.date())

    # Clinic information and departments
    clinic_info = getattr(settings, 'CLINIC_INFO', {})
    departments = (
        Specialization.objects.annotate(
            doctor_count=Count(
                'doctors',
                filter=Q(doctors__user__is_active=True),
            )
        )
        .order_by('name')
    )

    # Active doctors for "Our doctors" card list
    active_doctors = (
        Doctor.objects.filter(user__is_active=True)
        .select_related('user', 'specialization')
        .order_by('specialization__name', 'user__first_name', 'user__last_name')
    )

    context = {
        'patient': patient,
        'next_appointment': next_appointment,
        'symptom_checks_count': symptom_checks_count,
        'symptom_checks': symptom_checks_count,
        'unpaid_invoices_count': unpaid_invoices_count,
        'unpaid_invoices': unpaid_invoices_count,
        # Mission 7A additions:
        'upcoming_appointments': upcoming_appointments,
        'tip_of_the_day': tip_of_the_day,
        'warning_signs': WARNING_SIGNS,
        'clinic_info': clinic_info,
        'departments': departments,
        'active_doctors': active_doctors,
        'health_disclaimer': HEALTH_DISCLAIMER,
    }
    return render(request, 'accounts/dashboard_patient.html', context)


@role_required('doctor')
def doctor_dashboard(request):
    """
    Doctor dashboard:
      - today's appointments
      - count of upcoming appointments
    (Quick links removed in Mission 7A)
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
    Admin dashboard:
      - total patients
      - total doctors
      - appointments today
      - revenue (sum of paid invoices)
      - unpaid invoice count
      - table of the 10 most recent appointments
      - quick management links (retained)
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


# ─── Educational Health Tips (Mission 7A) ────────────────────────────────────

@login_required
def health_tips_view(request):
    """
    Educational health page showing all health tips and warning signs.
    Displays the mandatory disclaimer note.
    """
    context = {
        'health_tips': HEALTH_TIPS,
        'warning_signs': WARNING_SIGNS,
        'disclaimer': HEALTH_DISCLAIMER,
    }
    return render(request, 'accounts/health_tips.html', context)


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
