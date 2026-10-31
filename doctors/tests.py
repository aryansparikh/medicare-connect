"""
doctors/tests.py

Comprehensive tests for Mission 2A:
  - Role-based access control for 'Add doctor' page (403 for patient & non-head doctor).
  - Add doctor form security (never allows creating head doctor or admin).
  - Forced password change on first login via ForcePasswordChangeMiddleware.
  - Password change form clears must_change_password flag.
  - Management command create_head_doctor creates a valid head doctor.
  - Default specializations verification.

Run with:
    python manage.py test doctors
"""

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from doctors.models import Doctor, Specialization

User = get_user_model()


class DoctorsBaseTestCase(TestCase):
    """Base setup with common fixtures and helper methods."""

    def setUp(self):
        # Retrieve seeded specialization
        self.spec = Specialization.objects.first()
        if not self.spec:
            self.spec = Specialization.objects.create(name='General Physician')

        # 1. Admin user
        self.admin_user = User.objects.create_user(
            username='admin_user',
            password='AdminPassword123!',
            email='admin@example.com',
            role=User.ADMIN,
        )

        # 2. Head doctor
        self.head_doc_user = User.objects.create_user(
            username='head_doctor',
            password='HeadDocPass123!',
            email='headdoc@example.com',
            role=User.DOCTOR,
        )
        self.head_doctor = Doctor.objects.create(
            user=self.head_doc_user,
            specialization=self.spec,
            qualification='MBBS, MD',
            consultation_fee=500.00,
            experience_years=15,
            is_head_doctor=True,
            must_change_password=False,
        )

        # 3. Regular doctor (non-head doctor)
        self.regular_doc_user = User.objects.create_user(
            username='regular_doctor',
            password='RegularDocPass123!',
            email='regulardoc@example.com',
            role=User.DOCTOR,
        )
        self.regular_doctor = Doctor.objects.create(
            user=self.regular_doc_user,
            specialization=self.spec,
            qualification='MBBS',
            consultation_fee=300.00,
            experience_years=3,
            is_head_doctor=False,
            must_change_password=False,
        )

        # 4. Patient user
        self.patient_user = User.objects.create_user(
            username='patient_user',
            password='PatientPass123!',
            email='patient@example.com',
            role=User.PATIENT,
        )

        self.add_doctor_url = reverse('doctors:add_doctor')
        self.login_url = reverse('accounts:login')
        self.password_change_url = reverse('accounts:password_change')
        self.dashboard_url = reverse('accounts:dashboard')


class AddDoctorAccessTests(DoctorsBaseTestCase):
    """Verify that only the head doctor or admin can access the Add doctor page."""

    def test_anonymous_user_redirected_to_login(self):
        """Anonymous user trying to visit Add doctor page must be redirected to login."""
        response = self.client.get(self.add_doctor_url)
        self.assertRedirects(
            response,
            f'{self.login_url}?next={self.add_doctor_url}',
            fetch_redirect_response=False,
        )

    def test_patient_gets_403_on_add_doctor_page(self):
        """A patient user must receive HTTP 403 Forbidden on the Add doctor page."""
        self.client.force_login(self.patient_user)
        response = self.client.get(self.add_doctor_url)
        self.assertEqual(response.status_code, 403)
        self.assertTemplateUsed(response, '403.html')

    def test_non_head_doctor_gets_403_on_add_doctor_page(self):
        """
        A regular doctor (is_head_doctor=False) must receive HTTP 403 Forbidden.
        The server enforces this check beyond the generic role decorator.
        """
        self.client.force_login(self.regular_doc_user)
        response = self.client.get(self.add_doctor_url)
        self.assertEqual(response.status_code, 403)
        self.assertTemplateUsed(response, '403.html')

    def test_head_doctor_can_access_add_doctor_page(self):
        """The head doctor must have access to the Add doctor page (HTTP 200)."""
        self.client.force_login(self.head_doc_user)
        response = self.client.get(self.add_doctor_url)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'doctors/add_doctor.html')

    def test_admin_can_access_add_doctor_page(self):
        """An administrator must also have access to the Add doctor page (HTTP 200)."""
        self.client.force_login(self.admin_user)
        response = self.client.get(self.add_doctor_url)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'doctors/add_doctor.html')


class AddDoctorSecurityAndCreationTests(DoctorsBaseTestCase):
    """Verify security rules and object creation when adding doctors."""

    def setUp(self):
        super().setUp()
        self.doctor_data = {
            'username': 'new_dr_clark',
            'first_name': 'Clark',
            'last_name': 'Kent',
            'email': 'dr.clark@example.com',
            'contact_no': '9876543210',
            'specialization': self.spec.id,
            'qualification': 'MBBS, MS',
            'consultation_fee': '450.00',
            'experience_years': '5',
        }

    def test_head_doctor_creates_new_doctor_successfully(self):
        """
        Head doctor can submit valid data to create a new doctor.
        The created doctor must have role='doctor', is_head_doctor=False,
        and must_change_password=True.
        """
        self.client.force_login(self.head_doc_user)
        response = self.client.post(self.add_doctor_url, self.doctor_data, follow=True)
        self.assertEqual(response.status_code, 200)

        new_user = User.objects.get(username='new_dr_clark')
        self.assertEqual(new_user.role, User.DOCTOR)
        self.assertEqual(new_user.first_name, 'Clark')
        self.assertEqual(new_user.email, 'dr.clark@example.com')

        new_doctor = Doctor.objects.get(user=new_user)
        self.assertEqual(new_doctor.specialization, self.spec)
        self.assertFalse(new_doctor.is_head_doctor, 'New doctor must NEVER be head doctor')
        self.assertTrue(new_doctor.must_change_password, 'New doctor must be forced to change password')

    def test_admin_creates_new_doctor_successfully(self):
        """Admin can also submit valid data to create a new doctor."""
        self.client.force_login(self.admin_user)
        response = self.client.post(self.add_doctor_url, self.doctor_data, follow=True)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(User.objects.filter(username='new_dr_clark').exists())

    def test_submitting_form_cannot_create_head_doctor_or_admin(self):
        """
        Attempting to inject role='admin' or is_head_doctor=True in POST data
        MUST be ignored by the server.
        """
        self.client.force_login(self.head_doc_user)
        injected_data = {
            **self.doctor_data,
            'role': 'admin',
            'is_head_doctor': True,
            'is_superuser': True,
            'is_staff': True,
        }
        response = self.client.post(self.add_doctor_url, injected_data, follow=True)
        self.assertEqual(response.status_code, 200)

        new_user = User.objects.get(username='new_dr_clark')
        self.assertEqual(new_user.role, User.DOCTOR, 'Server must enforce role=doctor')
        self.assertFalse(new_user.is_superuser)
        self.assertFalse(new_user.is_staff)

        new_doctor = Doctor.objects.get(user=new_user)
        self.assertFalse(new_doctor.is_head_doctor, 'Server must enforce is_head_doctor=False')


class ForcePasswordChangeTests(DoctorsBaseTestCase):
    """Test the ForcePasswordChangeMiddleware and password change workflow."""

    def setUp(self):
        super().setUp()
        self.temp_password = 'TemporaryPass123!'
        self.new_doc_user = User.objects.create_user(
            username='temp_doctor',
            password=self.temp_password,
            email='tempdr@example.com',
            role=User.DOCTOR,
        )
        self.new_doctor = Doctor.objects.create(
            user=self.new_doc_user,
            specialization=self.spec,
            qualification='MBBS',
            consultation_fee=350.00,
            experience_years=2,
            is_head_doctor=False,
            must_change_password=True,   # flag is True
        )

    def test_new_doctor_forced_to_change_password_on_login(self):
        """
        A doctor with must_change_password=True attempting to visit any normal page
        must be intercepted and redirected to the password change page.
        """
        self.client.force_login(self.new_doc_user)
        response = self.client.get(self.dashboard_url)
        self.assertRedirects(response, self.password_change_url)

    def test_new_doctor_can_access_password_change_page(self):
        """Password change page itself must not redirect (must be exempt from middleware)."""
        self.client.force_login(self.new_doc_user)
        response = self.client.get(self.password_change_url)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'accounts/password_change.html')

    def test_password_change_clears_must_change_password_flag(self):
        """
        When the doctor submits valid old & new passwords, the must_change_password
        flag is set to False, and subsequent visits to the dashboard succeed.
        """
        self.client.force_login(self.new_doc_user)
        new_password = 'NewSecurePassword456!'

        response = self.client.post(self.password_change_url, {
            'old_password': self.temp_password,
            'new_password1': new_password,
            'new_password2': new_password,
        })
        self.assertRedirects(response, self.dashboard_url)

        # Refresh from database
        self.new_doctor.refresh_from_db()
        self.assertFalse(self.new_doctor.must_change_password)

        # Dashboard now returns 200 without redirect
        dash_response = self.client.get(self.dashboard_url)
        self.assertEqual(dash_response.status_code, 200)


class ManagementCommandAndSeedTests(TestCase):
    """Test the create_head_doctor management command and specialization seeding."""

    def test_create_head_doctor_command_creates_valid_head_doctor(self):
        """Running create_head_doctor creates a doctor with is_head_doctor=True."""
        spec = Specialization.objects.first()
        if not spec:
            spec = Specialization.objects.create(name='Cardiologist')

        call_command(
            'create_head_doctor',
            username='cmd_head_doc',
            password='SecureHeadPass123!',
            first_name='Gregory',
            last_name='House',
            email='house@example.com',
            contact_no='1234567890',
            specialization=spec.name,
            qualification='MD',
            fee=800.0,
            experience=20,
        )

        user = User.objects.get(username='cmd_head_doc')
        self.assertEqual(user.role, User.DOCTOR)
        self.assertEqual(user.first_name, 'Gregory')

        doctor = Doctor.objects.get(user=user)
        self.assertTrue(doctor.is_head_doctor)
        self.assertFalse(doctor.must_change_password)
        self.assertEqual(doctor.specialization, spec)

    def test_default_specializations_exist(self):
        """Ensure all 6 default specializations specified in requirements exist."""
        expected = [
            'General Physician',
            'Cardiologist',
            'Neurologist',
            'Dermatologist',
            'Orthopedist',
            'Pediatrician',
        ]
        existing = list(Specialization.objects.values_list('name', flat=True))
        for name in expected:
            self.assertIn(name, existing, f"Specialization '{name}' is missing.")


class DoctorDisplayNameTests(TestCase):
    """
    Tests for Doctor.display_name property and prefix stripping in AddDoctorForm.
    """

    def setUp(self):
        self.spec = Specialization.objects.first()
        if not self.spec:
            self.spec = Specialization.objects.create(name='General Physician')

    def test_display_name_with_various_name_inputs(self):
        """
        Verify display_name returns 'Dr. Arvind Rathod' whether the user's name is:
          - 'Arvind Rathod'
          - 'Dr. Arvind Rathod'
          - 'dr Arvind Rathod'
        """
        test_cases = [
            ('user_clean', 'Arvind', 'Rathod'),
            ('user_with_dot', 'Dr. Arvind', 'Rathod'),
            ('user_lower_nodot', 'dr Arvind', 'Rathod'),
        ]

        for username, first_name, last_name in test_cases:
            user = User.objects.create_user(
                username=username,
                password='TestPassword123!',
                first_name=first_name,
                last_name=last_name,
                role=User.DOCTOR,
            )
            doctor = Doctor.objects.create(
                user=user,
                specialization=self.spec,
                qualification='MBBS',
                consultation_fee=300.0,
            )
            self.assertEqual(
                doctor.display_name,
                'Dr. Arvind Rathod',
                f"Failed for name '{first_name} {last_name}'. Expected 'Dr. Arvind Rathod', got '{doctor.display_name}'."
            )

    def test_add_doctor_form_strips_leading_dr_prefix(self):
        """
        AddDoctorForm must strip leading 'Dr.' or 'dr' from name before saving.
        """
        from doctors.forms import AddDoctorForm

        form_data = {
            'username': 'dr_arvind_test',
            'first_name': 'Dr. Arvind',
            'last_name': 'Rathod',
            'email': 'arvind@example.com',
            'contact_no': '9988776655',
            'specialization': self.spec.id,
            'qualification': 'MBBS',
            'consultation_fee': '500.00',
            'experience_years': '10',
        }
        form = AddDoctorForm(data=form_data)
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data['first_name'], 'Arvind')
        self.assertEqual(form.cleaned_data['last_name'], 'Rathod')
