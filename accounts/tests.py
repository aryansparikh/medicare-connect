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

from django.test import TestCase
from django.urls import reverse

from .models import User
from patients.models import Patient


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
