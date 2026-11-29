"""
accounts/tests.py

Tests for Mission 1: accounts, roles, registration, dashboards, decorators.

Run with:  python manage.py test accounts

Covers:
  - Registration sets role=patient and ignores a submitted role value
  - Registration creates a linked Patient profile
  - Patient gets 403 on doctor and admin dashboard URLs
  - Anonymous user is redirected to login
  - Each role lands on the correct dashboard
  - Wrong password shows a vague error message
  - Logout adds a flash message and requires POST
"""

from datetime import date, time, timedelta
from decimal import Decimal

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .health_tips import HEALTH_DISCLAIMER, HEALTH_TIPS, WARNING_SIGNS, get_tip_of_the_day
from .models import User
from appointments.models import Appointment
from billing.models import Billing
from doctors.models import Doctor, Specialization
from patients.models import Patient
from prediction.models import SymptomRecord


# ── Helper to create users quickly ───────────────────────────────────────────

def make_user(username, role, password='TestPass123!'):
    return User.objects.create_user(username=username, password=password, role=role)


# ── Registration tests ────────────────────────────────────────────────────────

class RegistrationTests(TestCase):

    def setUp(self):
        self.url = reverse('accounts:register')
        self.valid_data = {
            'username':   'newpatient',
            'first_name': 'New',
            'last_name':  'Patient',
            'email':      'new@example.com',
            'password1':  'TestPass123!',
            'password2':  'TestPass123!',
            'age':        '25',
            'gender':     'M',
        }

    def test_registration_sets_role_to_patient(self):
        """Successful registration must produce role=patient regardless of POST data."""
        data = {**self.valid_data, 'role': 'admin'}   # attempted injection
        response = self.client.post(self.url, data)
        self.assertEqual(response.status_code, 302)
        user = User.objects.get(username='newpatient')
        self.assertEqual(user.role, User.PATIENT,
                         'Server must force role=patient; injected value must be ignored.')

    def test_registration_ignores_posted_role(self):
        """Even if role=doctor is in the POST body, the saved role must be patient."""
        data = {**self.valid_data, 'username': 'tricky', 'role': 'doctor'}
        self.client.post(self.url, data)
        user = User.objects.get(username='tricky')
        self.assertNotEqual(user.role, 'doctor')
        self.assertEqual(user.role, User.PATIENT)

    def test_registration_creates_patient_profile(self):
        """A Patient profile must be created alongside the User."""
        self.client.post(self.url, self.valid_data)
        user = User.objects.get(username='newpatient')
        self.assertTrue(
            Patient.objects.filter(user=user).exists(),
            'Patient profile was not created during registration.',
        )

    def test_registration_saves_age_and_gender(self):
        """age and gender submitted in the form must be stored in the Patient profile."""
        self.client.post(self.url, self.valid_data)
        patient = Patient.objects.get(user__username='newpatient')
        self.assertEqual(patient.age, 25)
        self.assertEqual(patient.gender, 'M')

    def test_mismatched_passwords_rejected(self):
        """Password mismatch must re-render the form (200), not create a user."""
        data = {**self.valid_data, 'password2': 'Different!'}
        response = self.client.post(self.url, data)
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username='newpatient').exists())

    def test_registration_redirects_to_dashboard(self):
        """After successful registration the user is redirected to their dashboard."""
        response = self.client.post(self.url, self.valid_data)
        self.assertRedirects(response, reverse('accounts:dashboard'),
                             fetch_redirect_response=False)


# ── Role access-control tests (role_required decorator) ──────────────────────

class RoleAccessTests(TestCase):

    def setUp(self):
        self.patient = make_user('pat', User.PATIENT)
        self.doctor  = make_user('doc', User.DOCTOR)
        self.admin   = make_user('adm', User.ADMIN)

        self.patient_url = reverse('accounts:dashboard_patient')
        self.doctor_url  = reverse('accounts:dashboard_doctor')
        self.admin_url   = reverse('accounts:dashboard_admin')
        self.login_url   = reverse('accounts:login')

    # ── Anonymous redirects ───────────────────────────────────────────────────

    def test_anonymous_patient_dashboard_redirects_to_login(self):
        response = self.client.get(self.patient_url)
        self.assertRedirects(response, f'{self.login_url}?next={self.patient_url}',
                             fetch_redirect_response=False)

    def test_anonymous_doctor_dashboard_redirects_to_login(self):
        response = self.client.get(self.doctor_url)
        self.assertRedirects(response, f'{self.login_url}?next={self.doctor_url}',
                             fetch_redirect_response=False)

    def test_anonymous_admin_dashboard_redirects_to_login(self):
        response = self.client.get(self.admin_url)
        self.assertRedirects(response, f'{self.login_url}?next={self.admin_url}',
                             fetch_redirect_response=False)

    # ── Patient can only see patient dashboard ────────────────────────────────

    def test_patient_can_access_patient_dashboard(self):
        self.client.force_login(self.patient)
        response = self.client.get(self.patient_url)
        self.assertEqual(response.status_code, 200)

    def test_patient_gets_403_on_doctor_dashboard(self):
        self.client.force_login(self.patient)
        response = self.client.get(self.doctor_url)
        self.assertEqual(response.status_code, 403)

    def test_patient_gets_403_on_admin_dashboard(self):
        self.client.force_login(self.patient)
        response = self.client.get(self.admin_url)
        self.assertEqual(response.status_code, 403)

    # ── Doctor can only see doctor dashboard ──────────────────────────────────

    def test_doctor_can_access_doctor_dashboard(self):
        self.client.force_login(self.doctor)
        response = self.client.get(self.doctor_url)
        self.assertEqual(response.status_code, 200)

    def test_doctor_gets_403_on_patient_dashboard(self):
        self.client.force_login(self.doctor)
        response = self.client.get(self.patient_url)
        self.assertEqual(response.status_code, 403)

    def test_doctor_gets_403_on_admin_dashboard(self):
        self.client.force_login(self.doctor)
        response = self.client.get(self.admin_url)
        self.assertEqual(response.status_code, 403)

    # ── Admin can only see admin dashboard ────────────────────────────────────

    def test_admin_can_access_admin_dashboard(self):
        self.client.force_login(self.admin)
        response = self.client.get(self.admin_url)
        self.assertEqual(response.status_code, 200)

    def test_admin_gets_403_on_patient_dashboard(self):
        self.client.force_login(self.admin)
        response = self.client.get(self.patient_url)
        self.assertEqual(response.status_code, 403)

    # ── dashboard_view routes each role correctly ─────────────────────────────

    def test_patient_dashboard_view_returns_200(self):
        self.client.force_login(self.patient)
        response = self.client.get(reverse('accounts:dashboard'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Patient')

    def test_doctor_dashboard_view_returns_200(self):
        self.client.force_login(self.doctor)
        response = self.client.get(reverse('accounts:dashboard'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Doctor')

    def test_admin_dashboard_view_returns_200(self):
        self.client.force_login(self.admin)
        response = self.client.get(reverse('accounts:dashboard'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Admin')


# ── Login / logout tests ──────────────────────────────────────────────────────

class LoginLogoutTests(TestCase):

    def setUp(self):
        self.user = make_user('logintest', User.PATIENT)
        self.login_url = reverse('accounts:login')

    def test_wrong_password_shows_error(self):
        """Wrong credentials must re-render the login page with a vague error."""
        response = self.client.post(self.login_url, {
            'username': 'logintest', 'password': 'Wrong!'
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Invalid username or password.')
        self.assertFalse(response.wsgi_request.user.is_authenticated)

    def test_wrong_username_shows_error(self):
        response = self.client.post(self.login_url, {
            'username': 'nobody', 'password': 'anything'
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Invalid username or password.')

    def test_correct_login_redirects(self):
        response = self.client.post(self.login_url, {
            'username': 'logintest', 'password': 'TestPass123!'
        })
        self.assertRedirects(response, reverse('accounts:dashboard'),
                             fetch_redirect_response=False)

    def test_logout_flash_message(self):
        self.client.force_login(self.user)
        response = self.client.post(reverse('accounts:logout'), follow=True)
        msgs = [str(m) for m in response.context['messages']]
        self.assertTrue(any('logged out' in m.lower() for m in msgs))

    def test_logout_requires_post(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse('accounts:logout'))
        self.assertEqual(response.status_code, 405)


class PatientAdminDeletionTests(TestCase):
    """
    Deleting a Patient or User from Django admin must remove both the Patient
    profile and the User row so the same username can register again.
    """

    def setUp(self):
        self.superuser = User.objects.create_superuser(
            username='admin_del_test',
            password='AdminPass123!',
            email='admindel@example.com',
            role=User.ADMIN,
        )
        self.reg_data = {
            'username':   'reusable_patient',
            'first_name': 'Priya',
            'last_name':  'Sharma',
            'email':      'priya_test@example.com',
            'password1':  'PatientPass123!',
            'password2':  'PatientPass123!',
            'age':        '28',
            'gender':     'F',
        }

    def test_delete_patient_in_admin_frees_username(self):
        self.client.post(reverse('accounts:register'), self.reg_data)
        self.client.logout()
        patient = Patient.objects.get(user__username='reusable_patient')

        self.client.force_login(self.superuser)
        delete_url = reverse('admin:patients_patient_delete', args=[patient.pk])
        resp = self.client.post(delete_url, {'post': 'yes'})
        self.assertEqual(resp.status_code, 302)
        self.client.logout()

        self.assertFalse(Patient.objects.filter(pk=patient.pk).exists())
        self.assertFalse(User.objects.filter(username='reusable_patient').exists())

        resp2 = self.client.post(reverse('accounts:register'), self.reg_data)
        self.assertEqual(resp2.status_code, 302)
        self.assertTrue(Patient.objects.filter(user__username='reusable_patient').exists())

    def test_delete_patient_user_in_admin_frees_username(self):
        self.client.post(reverse('accounts:register'), self.reg_data)
        self.client.logout()
        user = User.objects.get(username='reusable_patient')

        self.client.force_login(self.superuser)
        delete_url = reverse('admin:accounts_user_delete', args=[user.pk])
        resp = self.client.post(delete_url, {'post': 'yes'})
        self.assertEqual(resp.status_code, 302)
        self.client.logout()

        self.assertFalse(User.objects.filter(username='reusable_patient').exists())
        self.assertFalse(Patient.objects.filter(user_id=user.pk).exists())

        resp2 = self.client.post(reverse('accounts:register'), self.reg_data)
        self.assertEqual(resp2.status_code, 302)
        self.assertTrue(Patient.objects.filter(user__username='reusable_patient').exists())


class UserAdminPatientProfileSyncTests(TestCase):
    """
    Adding a user or changing a user's role to 'patient' in Django admin
    must automatically create a Patient profile so they appear in Patients too.
    """

    def setUp(self):
        self.superuser = User.objects.create_superuser(
            username='admin_sync_test',
            password='AdminPass123!',
            email='adminsync@example.com',
            role=User.ADMIN,
        )

    def test_adding_patient_user_in_admin_creates_patient_profile(self):
        self.client.force_login(self.superuser)
        add_url = reverse('admin:accounts_user_add')
        resp = self.client.post(add_url, {
            'username': 'admin_created_pat',
            'password1': 'StrongPass123!',
            'password2': 'StrongPass123!',
            'role': User.PATIENT,
            'contact_no': '',
        })
        self.assertEqual(resp.status_code, 302)
        user = User.objects.get(username='admin_created_pat')
        self.assertTrue(Patient.objects.filter(user=user).exists())

    def test_changing_user_role_to_patient_in_admin_creates_patient_profile(self):
        existing_user = User.objects.create_user(
            username='role_switch_user',
            password='StrongPass123!',
            role=User.ADMIN,
            date_joined='2026-10-31 12:00:00+00:00',
        )
        self.assertFalse(Patient.objects.filter(user=existing_user).exists())

        self.client.force_login(self.superuser)
        change_url = reverse('admin:accounts_user_change', args=[existing_user.pk])
        resp = self.client.post(change_url, {
            'username': existing_user.username,
            'password': existing_user.password,
            'first_name': 'Priya',
            'last_name': '',
            'email': '',
            'role': User.PATIENT,
            'contact_no': '',
            'is_active': 'on',
            'date_joined_0': '2026-10-31',
            'date_joined_1': '12:00:00',
        })
        self.assertEqual(resp.status_code, 302)
        existing_user.refresh_from_db()
        self.assertEqual(existing_user.role, User.PATIENT)
        self.assertTrue(Patient.objects.filter(user=existing_user).exists())


# ── Mission 6A: Dashboard metrics & access control tests ─────────────────────

class DashboardMetricsAndAccessTests(TestCase):
    """
    Tests for Mission 6A:
      - Patient dashboard: next appointment, symptom checks count, unpaid invoices count, quick links
      - Doctor dashboard: today's appointments, upcoming count, quick links
      - Admin dashboard: total patients, total doctors, today's appointments, revenue, unpaid invoices, 10 recent appointments
      - Access control: each user can only see data they are allowed to see
    """

    def setUp(self):
        self.spec1 = Specialization.objects.filter(name='Cardiologist').first()
        if not self.spec1:
            self.spec1 = Specialization.objects.create(name='Cardiologist')

        self.spec2 = Specialization.objects.filter(name='Dermatologist').first()
        if not self.spec2:
            self.spec2 = Specialization.objects.create(name='Dermatologist')

        # Patients
        self.pat_u1 = User.objects.create_user(
            username='dash_pat1', password='Password123!', role=User.PATIENT,
            first_name='Aarav', last_name='Patel',
        )
        self.pat1, _ = Patient.objects.get_or_create(user=self.pat_u1)

        self.pat_u2 = User.objects.create_user(
            username='dash_pat2', password='Password123!', role=User.PATIENT,
            first_name='Diya', last_name='Mehta',
        )
        self.pat2, _ = Patient.objects.get_or_create(user=self.pat_u2)

        # Doctors
        self.doc_u1 = User.objects.create_user(
            username='dash_doc1', password='Password123!', role=User.DOCTOR,
            first_name='Sanjay', last_name='Deshmukh',
        )
        self.doc1 = Doctor.objects.create(
            user=self.doc_u1, specialization=self.spec1, consultation_fee=500,
        )

        self.doc_u2 = User.objects.create_user(
            username='dash_doc2', password='Password123!', role=User.DOCTOR,
            first_name='Anjali', last_name='Nair',
        )
        self.doc2 = Doctor.objects.create(
            user=self.doc_u2, specialization=self.spec2, consultation_fee=600,
        )

        # Admin
        self.admin_user = User.objects.create_user(
            username='dash_admin', password='Password123!', role=User.ADMIN,
            first_name='Super', last_name='Admin',
        )

        now = timezone.localtime(timezone.now())
        self.today = now.date()
        self.tomorrow = self.today + timedelta(days=1)
        self.yesterday = self.today - timedelta(days=1)

    def test_patient_dashboard_shows_correct_numbers_and_quick_links(self):
        """Patient dashboard shows earliest next appointment, checks count, unpaid invoices count, and patient's data."""
        # Patient 1 has 1 upcoming scheduled appointment tomorrow
        p1_upcoming = Appointment.objects.create(
            patient=self.pat1, doctor=self.doc1,
            appt_date=self.tomorrow, time_slot=time(10, 0),
            status=Appointment.SCHEDULED,
        )
        # Patient 1 has 1 completed past appointment with unpaid invoice
        p1_past = Appointment.objects.create(
            patient=self.pat1, doctor=self.doc1,
            appt_date=self.yesterday, time_slot=time(10, 0),
            status=Appointment.COMPLETED,
        )
        Billing.objects.create(
            appointment=p1_past, amount=Decimal('500.00'), payment_status='unpaid',
        )
        # Patient 1 has 2 symptom checks
        SymptomRecord.objects.create(
            patient=self.pat1, symptoms=['fever'], predicted_disease='Malaria', recommended_specialty='General Physician',
        )
        SymptomRecord.objects.create(
            patient=self.pat1, symptoms=['rash'], predicted_disease='Acne', recommended_specialty='Dermatologist',
        )

        # Patient 2 has data that must NOT leak into Patient 1's dashboard
        p2_past = Appointment.objects.create(
            patient=self.pat2, doctor=self.doc2,
            appt_date=self.yesterday, time_slot=time(11, 0),
            status=Appointment.COMPLETED,
        )
        Billing.objects.create(
            appointment=p2_past, amount=Decimal('600.00'), payment_status='unpaid',
        )
        SymptomRecord.objects.create(
            patient=self.pat2, symptoms=['cough'], predicted_disease='Cold', recommended_specialty='General Physician',
        )

        self.client.force_login(self.pat_u1)
        resp = self.client.get(reverse('accounts:dashboard_patient'))
        self.assertEqual(resp.status_code, 200)

        # Context metrics
        self.assertEqual(resp.context['next_appointment'].pk, p1_upcoming.pk)
        self.assertEqual(resp.context['symptom_checks_count'], 2)
        self.assertEqual(resp.context['unpaid_invoices_count'], 1)

        # Quick links section has been removed from patient dashboard
        self.assertNotContains(resp, 'Quick Links')
        self.assertNotContains(resp, 'Quick Actions')

        # Content shows patient 1's doctor display name
        content = resp.content.decode()
        self.assertIn(self.doc1.display_name, content)
        # Does NOT leak patient 2's name or patient 2's private records
        self.assertNotIn('Diya Mehta', content)

    def test_patient_dashboard_empty_state_when_no_appointments(self):
        """When a patient has no upcoming appointments, dashboard shows 'None scheduled'."""
        self.client.force_login(self.pat_u1)
        resp = self.client.get(reverse('accounts:dashboard_patient'))
        self.assertEqual(resp.status_code, 200)
        self.assertIsNone(resp.context['next_appointment'])
        self.assertContains(resp, 'None scheduled')

    def test_doctor_dashboard_shows_correct_numbers_and_quick_links(self):
        """Doctor dashboard displays today's appointments, upcoming count, and no Quick Links section."""
        # Doctor 1: 2 appointments today, 1 tomorrow, 1 yesterday
        appt_today1 = Appointment.objects.create(
            patient=self.pat1, doctor=self.doc1,
            appt_date=self.today, time_slot=time(10, 0),
            status=Appointment.SCHEDULED,
        )
        appt_today2 = Appointment.objects.create(
            patient=self.pat2, doctor=self.doc1,
            appt_date=self.today, time_slot=time(11, 0),
            status=Appointment.COMPLETED,
        )
        appt_tomorrow = Appointment.objects.create(
            patient=self.pat1, doctor=self.doc1,
            appt_date=self.tomorrow, time_slot=time(10, 0),
            status=Appointment.SCHEDULED,
        )
        appt_yesterday = Appointment.objects.create(
            patient=self.pat1, doctor=self.doc1,
            appt_date=self.yesterday, time_slot=time(10, 0),
            status=Appointment.COMPLETED,
        )

        # Doctor 2 appointments (must NOT appear on Doctor 1's dashboard)
        pat3_user = User.objects.create_user(username='other_pat_dash', password='Password123!', role=User.PATIENT)
        pat3 = Patient.objects.create(user=pat3_user)
        Appointment.objects.create(
            patient=pat3, doctor=self.doc2,
            appt_date=self.today, time_slot=time(12, 0),
            status=Appointment.SCHEDULED,
        )

        self.client.force_login(self.doc_u1)
        resp = self.client.get(reverse('accounts:dashboard_doctor'))
        self.assertEqual(resp.status_code, 200)

        # Context metrics
        self.assertEqual(resp.context['today_appointments'].count(), 2)
        # Upcoming appointments include tomorrow and today's upcoming slot if in future
        self.assertGreaterEqual(resp.context['upcoming_appointments_count'], 1)

        # Quick links section has been removed from doctor dashboard
        self.assertNotContains(resp, 'Quick Links')
        self.assertNotContains(resp, 'Quick Actions')

        # Doctor navbar still retains appointments, availability, and profile links
        content = resp.content.decode()
        self.assertIn(reverse('appointments:doctor_list'), content)
        self.assertIn(reverse('doctors:availability'), content)
        self.assertIn(reverse('doctors:profile'), content)

        # Patients of Doctor 1 appear
        self.assertIn('Aarav Patel', content)
        # Patient of Doctor 2 does NOT appear
        self.assertNotIn('other_pat_dash', content)

    def test_admin_dashboard_shows_correct_numbers_and_recent_appointments(self):
        """Admin dashboard displays total patients, doctors, today's appointments, revenue, and unpaid count."""
        # 1 appointment today
        appt_today = Appointment.objects.create(
            patient=self.pat1, doctor=self.doc1,
            appt_date=self.today, time_slot=time(9, 0),
            status=Appointment.COMPLETED,
        )
        b_paid1 = Billing.objects.create(
            appointment=appt_today, amount=Decimal('500.00'), payment_status='paid',
        )

        # 1 appointment yesterday with paid billing
        appt_past = Appointment.objects.create(
            patient=self.pat2, doctor=self.doc2,
            appt_date=self.yesterday, time_slot=time(14, 0),
            status=Appointment.COMPLETED,
        )
        b_paid2 = Billing.objects.create(
            appointment=appt_past, amount=Decimal('700.00'), payment_status='paid',
        )

        # 1 appointment with unpaid billing
        appt_unpaid = Appointment.objects.create(
            patient=self.pat1, doctor=self.doc2,
            appt_date=self.yesterday, time_slot=time(15, 0),
            status=Appointment.COMPLETED,
        )
        b_unpaid = Billing.objects.create(
            appointment=appt_unpaid, amount=Decimal('600.00'), payment_status='unpaid',
        )

        self.client.force_login(self.admin_user)
        resp = self.client.get(reverse('accounts:dashboard_admin'))
        self.assertEqual(resp.status_code, 200)

        # Expected counts
        expected_patients = Patient.objects.count()
        expected_doctors = Doctor.objects.count()
        self.assertEqual(resp.context['total_patients'], expected_patients)
        self.assertEqual(resp.context['total_doctors'], expected_doctors)
        self.assertEqual(resp.context['appointments_today'], 1)
        self.assertEqual(resp.context['revenue'], Decimal('1200.00'))  # 500 + 700
        self.assertEqual(resp.context['unpaid_invoice_count'], 1)

        # Recent appointments table
        self.assertIn('recent_appointments', resp.context)
        self.assertEqual(len(resp.context['recent_appointments']), 3)

        content = resp.content.decode()
        self.assertIn("10 Most Recent Appointments", content)
        self.assertIn("Total Patients", content)
        self.assertIn("Revenue", content)
        self.assertIn("1200", content)

    def test_admin_dashboard_limits_recent_appointments_to_10(self):
        """Admin dashboard shows at most 10 appointments even if more exist."""
        # Create 14 appointments
        for i in range(14):
            day = self.today - timedelta(days=i + 1)
            Appointment.objects.create(
                patient=self.pat1, doctor=self.doc1,
                appt_date=day, time_slot=time(10, 0),
                status=Appointment.COMPLETED,
            )

        self.client.force_login(self.admin_user)
        resp = self.client.get(reverse('accounts:dashboard_admin'))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(len(resp.context['recent_appointments']), 10)

    def test_dashboard_access_control_isolation(self):
        """Patients, doctors, and admins cannot access each other's role dashboard endpoints."""
        # Patient cannot access doctor or admin dashboards
        self.client.force_login(self.pat_u1)
        self.assertEqual(self.client.get(reverse('accounts:dashboard_doctor')).status_code, 403)
        self.assertEqual(self.client.get(reverse('accounts:dashboard_admin')).status_code, 403)

        # Doctor cannot access patient or admin dashboards
        self.client.force_login(self.doc_u1)
        self.assertEqual(self.client.get(reverse('accounts:dashboard_patient')).status_code, 403)
        self.assertEqual(self.client.get(reverse('accounts:dashboard_admin')).status_code, 403)

        # Admin cannot access patient or doctor dashboards
        self.client.force_login(self.admin_user)
        self.assertEqual(self.client.get(reverse('accounts:dashboard_patient')).status_code, 403)
        self.assertEqual(self.client.get(reverse('accounts:dashboard_doctor')).status_code, 403)


# ── Mission 6B: seed_demo command tests ───────────────────────────────────────

class SeedDemoCommandTests(TestCase):
    """
    Tests for seed_demo management command:
      - Seeds admin, head doctor, 2 doctors with availability, 3 patients
      - Creates appointments, billings (paid and unpaid), and symptom records
      - Safe to run twice without duplicate key or record errors
      - Fails with CommandError when DEBUG is False
    """

    @override_settings(DEBUG=True)
    def test_seed_demo_executes_and_creates_records(self):
        call_command('seed_demo')
        self.assertTrue(User.objects.filter(username='admin_demo', role=User.ADMIN).exists())
        self.assertTrue(Doctor.objects.filter(user__username='dr_rathod', is_head_doctor=True).exists())
        self.assertTrue(Doctor.objects.filter(user__username='dr_neha').exists())
        self.assertTrue(Doctor.objects.filter(user__username='dr_rajesh').exists())
        self.assertTrue(Patient.objects.filter(user__username='patient_rahul').exists())
        self.assertTrue(Patient.objects.filter(user__username='patient_priya').exists())
        self.assertTrue(Patient.objects.filter(user__username='patient_amit').exists())
        self.assertGreaterEqual(Appointment.objects.count(), 5)
        self.assertGreaterEqual(Billing.objects.count(), 3)
        self.assertGreaterEqual(SymptomRecord.objects.count(), 3)

    @override_settings(DEBUG=True)
    def test_seed_demo_is_idempotent(self):
        call_command('seed_demo')
        user_count = User.objects.count()
        call_command('seed_demo')
        self.assertEqual(User.objects.count(), user_count)

    @override_settings(DEBUG=False)
    def test_seed_demo_fails_when_debug_is_false(self):
        with self.assertRaises(CommandError) as ctx:
            call_command('seed_demo')
        self.assertIn("DEBUG is False", str(ctx.exception))


# ── Mission 7A: Patient Dashboard & Health Tips Tests ─────────────────────────

class Mission7APatientDashboardAndHealthTipsTests(TestCase):
    """
    Tests for Mission 7A:
      1. Quick links are gone from patient and doctor dashboards, retained on admin dashboard.
      2. Health tip of the day rotates with the day of the year.
      3. "Our doctors" list shows only active doctors (user.is_active=True).
      4. "Upcoming appointments" section lists the patient's next 3 scheduled appointments.
      5. Warning signs section contains Heart attack, Stroke (FAST), and "In an emergency call 112."
      6. Mandatory health disclaimer "General health information only, not medical advice." is shown on health pages.
      7. Dedicated health tips page renders all 8 health tips as cards.
      8. Patient dashboard displays clinic info and departments from settings and database.
      9. Dashboards still only show logged-in user's own data.
    """

    def setUp(self):
        self.spec_cardio, _ = Specialization.objects.get_or_create(name='Cardiologist')
        self.spec_derma, _ = Specialization.objects.get_or_create(name='Dermatologist')
        self.spec_gp, _ = Specialization.objects.get_or_create(name='General Physician')

        # Patients
        self.pat_u1 = User.objects.create_user(
            username='m7_pat1', password='Password123!', role=User.PATIENT,
            first_name='Aarav', last_name='Patel',
        )
        self.pat1 = Patient.objects.create(user=self.pat_u1)

        self.pat_u2 = User.objects.create_user(
            username='m7_pat2', password='Password123!', role=User.PATIENT,
            first_name='Diya', last_name='Mehta',
        )
        self.pat2 = Patient.objects.create(user=self.pat_u2)

        # Active Doctor
        self.doc_u_active = User.objects.create_user(
            username='m7_doc_active', password='Password123!', role=User.DOCTOR,
            first_name='Kavita', last_name='Shah', is_active=True,
        )
        self.doc_active = Doctor.objects.create(
            user=self.doc_u_active,
            specialization=self.spec_cardio,
            qualification='MBBS, MD Cardiology',
            experience_years=12,
            consultation_fee=Decimal('800.00'),
        )

        # Inactive Doctor
        self.doc_u_inactive = User.objects.create_user(
            username='m7_doc_inactive', password='Password123!', role=User.DOCTOR,
            first_name='Vikram', last_name='Seth', is_active=False,
        )
        self.doc_inactive = Doctor.objects.create(
            user=self.doc_u_inactive,
            specialization=self.spec_derma,
            qualification='MBBS, MD Dermatology',
            experience_years=5,
            consultation_fee=Decimal('500.00'),
        )

        # Admin
        self.admin_user = User.objects.create_user(
            username='m7_admin', password='Password123!', role=User.ADMIN,
        )

        self.today = timezone.localtime(timezone.now()).date()

    def test_quick_links_removed_from_patient_and_doctor_retained_on_admin(self):
        """Quick Links section is removed from patient and doctor dashboards, but kept on admin dashboard."""
        # Patient dashboard: no Quick Links section
        self.client.force_login(self.pat_u1)
        resp_pat = self.client.get(reverse('accounts:dashboard_patient'))
        self.assertEqual(resp_pat.status_code, 200)
        self.assertNotContains(resp_pat, 'Quick Links')
        self.assertNotContains(resp_pat, 'Quick Actions')

        # Doctor dashboard: no Quick Links section
        self.client.force_login(self.doc_u_active)
        resp_doc = self.client.get(reverse('accounts:dashboard_doctor'))
        self.assertEqual(resp_doc.status_code, 200)
        self.assertNotContains(resp_doc, 'Quick Links')
        self.assertNotContains(resp_doc, 'Quick Actions')

        # Admin dashboard: still has Quick Links / Management Shortcuts
        self.client.force_login(self.admin_user)
        resp_admin = self.client.get(reverse('accounts:dashboard_admin'))
        self.assertEqual(resp_admin.status_code, 200)
        self.assertContains(resp_admin, 'Quick Links')

    def test_tip_of_the_day_changes_with_date(self):
        """Tip of the day is chosen by day of the year and changes daily."""
        day1 = date(2026, 3, 10)
        day2 = date(2026, 3, 11)
        day_wrap = date(2026, 3, 18)  # exactly 8 days later

        tip1 = get_tip_of_the_day(day1)
        tip2 = get_tip_of_the_day(day2)
        tip_wrap = get_tip_of_the_day(day_wrap)

        self.assertNotEqual(tip1['id'], tip2['id'])
        self.assertEqual(tip1['id'], tip_wrap['id'])
        self.assertEqual(len(HEALTH_TIPS), 8)
        self.assertIn('title', tip1)
        self.assertIn('text', tip1)

    def test_doctors_list_shows_only_active_doctors(self):
        """Our doctors section and department doctor counts only include active doctors."""
        self.client.force_login(self.pat_u1)
        resp = self.client.get(reverse('accounts:dashboard_patient'))
        self.assertEqual(resp.status_code, 200)

        # Context active_doctors must only contain doc_active
        active_doctors = resp.context['active_doctors']
        self.assertIn(self.doc_active, active_doctors)
        self.assertNotIn(self.doc_inactive, active_doctors)

        # HTML content
        content = resp.content.decode()
        self.assertIn(self.doc_active.display_name, content)
        self.assertNotIn(self.doc_inactive.display_name, content)

        # Department counts: Cardio has 1 active doctor, Derma has 0 active doctors
        dept_counts = {d.name: d.doctor_count for d in resp.context['departments']}
        self.assertEqual(dept_counts['Cardiologist'], 1)
        self.assertEqual(dept_counts['Dermatologist'], 0)

    def test_patient_dashboard_upcoming_appointments_limited_to_next_three(self):
        """Upcoming appointments on patient dashboard shows only the next 3 scheduled appointments."""
        # Create 5 scheduled appointments in future for pat1
        for i in range(1, 6):
            Appointment.objects.create(
                patient=self.pat1,
                doctor=self.doc_active,
                appt_date=self.today + timedelta(days=i),
                time_slot=time(9, 0),
                status=Appointment.SCHEDULED,
            )

        self.client.force_login(self.pat_u1)
        resp = self.client.get(reverse('accounts:dashboard_patient'))
        self.assertEqual(resp.status_code, 200)

        upcoming = resp.context['upcoming_appointments']
        self.assertEqual(len(upcoming), 3)
        # Check order: earliest date first
        self.assertEqual(upcoming[0].appt_date, self.today + timedelta(days=1))
        self.assertEqual(upcoming[1].appt_date, self.today + timedelta(days=2))
        self.assertEqual(upcoming[2].appt_date, self.today + timedelta(days=3))

    def test_warning_signs_and_emergency_call_strip(self):
        """Patient dashboard includes Heart attack, Stroke (FAST), and 'In an emergency call 112.'"""
        self.client.force_login(self.pat_u1)
        resp = self.client.get(reverse('accounts:dashboard_patient'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Know the warning signs')
        self.assertContains(resp, 'In an emergency call 112.')
        self.assertContains(resp, 'Heart attack')
        self.assertContains(resp, 'chest pain or pressure, pain spreading to the arm, jaw or back, breathlessness, cold sweat, nausea. Call 112 immediately.')
        self.assertContains(resp, 'Stroke (FAST)')
        self.assertContains(resp, 'Face drooping, Arm weakness, Speech difficulty, Time to call 112 immediately.')

    def test_mandatory_health_disclaimer_on_health_pages(self):
        """Every health page must show: 'General health information only, not medical advice.'"""
        # Patient dashboard
        self.client.force_login(self.pat_u1)
        resp_dash = self.client.get(reverse('accounts:dashboard_patient'))
        self.assertEqual(resp_dash.status_code, 200)
        self.assertContains(resp_dash, HEALTH_DISCLAIMER)

        # Health tips page
        resp_tips = self.client.get(reverse('accounts:health_tips'))
        self.assertEqual(resp_tips.status_code, 200)
        self.assertContains(resp_tips, HEALTH_DISCLAIMER)

    def test_health_tips_page_displays_all_eight_tips(self):
        """Dedicated health tips page renders all 8 health tips as cards and links back to dashboard."""
        self.client.force_login(self.pat_u1)
        resp = self.client.get(reverse('accounts:health_tips'))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(len(resp.context['health_tips']), 8)
        for tip in HEALTH_TIPS:
            self.assertContains(resp, tip['title'])
            self.assertContains(resp, tip['text'])
        # Also includes warning signs and emergency strip
        self.assertContains(resp, 'In an emergency call 112.')
        self.assertContains(resp, 'Heart attack')
        self.assertContains(resp, 'Stroke (FAST)')

    def test_about_clinic_info_and_doctor_booking_button(self):
        """Patient dashboard shows clinic details from CLINIC_INFO and active doctor booking button."""
        self.client.force_login(self.pat_u1)
        resp = self.client.get(reverse('accounts:dashboard_patient'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, settings.CLINIC_INFO['name'])
        self.assertContains(resp, settings.CLINIC_INFO['address'])
        self.assertContains(resp, settings.CLINIC_INFO['phone'])
        self.assertContains(resp, settings.CLINIC_INFO['email'])
        self.assertContains(resp, settings.CLINIC_INFO['opening_hours'])
        self.assertContains(resp, settings.CLINIC_INFO['emergency_number'])

        # Doctor booking link
        booking_url = f"{reverse('appointments:book')}?specialization={self.doc_active.specialization.id}"
        self.assertContains(resp, booking_url)

    def test_patient_dashboard_isolation_no_leak_of_other_patient_appointments(self):
        """Patient 1 only sees their own appointments and cannot see Patient 2's appointments."""
        Appointment.objects.create(
            patient=self.pat2,
            doctor=self.doc_active,
            appt_date=self.today + timedelta(days=1),
            time_slot=time(11, 0),
            status=Appointment.SCHEDULED,
        )

        self.client.force_login(self.pat_u1)
        resp = self.client.get(reverse('accounts:dashboard_patient'))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(len(resp.context['upcoming_appointments']), 0)
        self.assertNotContains(resp, 'Diya Mehta')



