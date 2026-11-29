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

from datetime import time

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from doctors.models import Availability, Doctor, Specialization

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
            'password': 'TempDoctorPass123!',
            'confirm_password': 'TempDoctorPass123!',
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
        self.assertTrue(new_user.check_password('TempDoctorPass123!'))

        new_doctor = Doctor.objects.get(user=new_user)
        self.assertEqual(new_doctor.specialization, self.spec)
        self.assertFalse(new_doctor.is_head_doctor, 'New doctor must NEVER be head doctor')
        self.assertTrue(new_doctor.must_change_password, 'New doctor must be forced to change password')

    def test_password_mismatch_shows_error(self):
        """Mismatched passwords must prevent creation and return form error."""
        self.client.force_login(self.head_doc_user)
        mismatched_data = {
            **self.doctor_data,
            'username': 'mismatch_user',
            'confirm_password': 'DifferentPassword456!',
        }
        response = self.client.post(self.add_doctor_url, mismatched_data)
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username='mismatch_user').exists())
        self.assertContains(response, 'Passwords do not match.')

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
            'password': 'TempPass123!',
            'confirm_password': 'TempPass123!',
            'specialization': self.spec.id,
            'qualification': 'MBBS',
            'consultation_fee': '500.00',
            'experience_years': '10',
        }
        form = AddDoctorForm(data=form_data)
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data['first_name'], 'Arvind')
        self.assertEqual(form.cleaned_data['last_name'], 'Rathod')

    def test_names_starting_with_dr_letters_not_mangled(self):
        """Names like 'Drew Carey' must not have 'Dr' stripped."""
        user = User.objects.create_user(
            username='drew_carey',
            password='TestPassword123!',
            first_name='Drew',
            last_name='Carey',
            role=User.DOCTOR,
        )
        doctor = Doctor.objects.create(
            user=user,
            specialization=self.spec,
            qualification='MBBS',
            consultation_fee=300.0,
        )
        self.assertEqual(doctor.display_name, 'Dr. Drew Carey')

    def test_dashboard_and_navbar_show_single_dr_prefix(self):
        """Templates must render display_name without duplicating 'Dr.'."""
        user = User.objects.create_user(
            username='dr_prefix_dash',
            password='TestPassword123!',
            first_name='Dr. Arvind',
            last_name='Rathod',
            role=User.DOCTOR,
        )
        Doctor.objects.create(
            user=user,
            specialization=self.spec,
            qualification='MBBS',
            consultation_fee=300.0,
        )
        self.client.force_login(user)
        response = self.client.get(reverse('accounts:dashboard'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Dr. Arvind Rathod')
        self.assertNotContains(response, 'Dr. Dr.')


class DoctorDeletionUsernameReuseTests(DoctorsBaseTestCase):
    """
    Deleting a Doctor (or its User) from Django admin must allow reusing
    the same username and email immediately afterward.
    """

    def setUp(self):
        super().setUp()
        self.superuser = User.objects.create_superuser(
            username='superadmin',
            password='SuperPassword123!',
            email='super@example.com',
            role=User.ADMIN,
        )
        self.doctor_payload = {
            'username': 'reusable_doc',
            'first_name': 'Krish',
            'last_name': 'Kulkarni',
            'email': 'krishk@example.com',
            'contact_no': '9876543210',
            'password': 'TempDocPass123!',
            'confirm_password': 'TempDocPass123!',
            'specialization': self.spec.id,
            'qualification': 'MBBS',
            'consultation_fee': '500.00',
            'experience_years': '5',
        }

    def test_delete_doctor_in_admin_allows_recreating_same_username(self):
        """Deleting a Doctor in Django admin must also remove its User row."""
        # Create doctor via Add Doctor page
        self.client.force_login(self.superuser)
        self.client.post(self.add_doctor_url, self.doctor_payload)
        doctor = Doctor.objects.get(user__username='reusable_doc')

        # Delete the Doctor object via Django admin single-object delete view
        delete_url = reverse('admin:doctors_doctor_delete', args=[doctor.pk])
        resp = self.client.post(delete_url, {'post': 'yes'})
        self.assertEqual(resp.status_code, 302)

        self.assertFalse(Doctor.objects.filter(pk=doctor.pk).exists())
        self.assertFalse(User.objects.filter(username='reusable_doc').exists())

        # Now recreating a doctor with the exact same username & email must succeed
        resp2 = self.client.post(self.add_doctor_url, self.doctor_payload, follow=True)
        self.assertEqual(resp2.status_code, 200)
        self.assertTrue(Doctor.objects.filter(user__username='reusable_doc').exists())

    def test_bulk_delete_doctor_in_admin_allows_recreating_same_username(self):
        """Bulk 'Delete selected doctors' action in Django admin must also delete linked Users."""
        self.client.force_login(self.superuser)
        self.client.post(self.add_doctor_url, self.doctor_payload)
        doctor = Doctor.objects.get(user__username='reusable_doc')

        changelist_url = reverse('admin:doctors_doctor_changelist')
        resp = self.client.post(changelist_url, {
            'action': 'delete_selected',
            '_selected_action': [str(doctor.pk)],
            'post': 'yes',
        })
        self.assertEqual(resp.status_code, 302)

        self.assertFalse(Doctor.objects.filter(pk=doctor.pk).exists())
        self.assertFalse(User.objects.filter(username='reusable_doc').exists())

    def test_delete_doctor_user_in_admin_allows_recreating_same_username(self):
        """Deleting the User directly in Django admin must cleanly delete both User and Doctor."""
        self.client.force_login(self.superuser)
        self.client.post(self.add_doctor_url, self.doctor_payload)
        user = User.objects.get(username='reusable_doc')

        delete_url = reverse('admin:accounts_user_delete', args=[user.pk])
        resp = self.client.post(delete_url, {'post': 'yes'})
        self.assertEqual(resp.status_code, 302)

        self.assertFalse(User.objects.filter(username='reusable_doc').exists())
        self.assertFalse(Doctor.objects.filter(user_id=user.pk).exists())

        resp2 = self.client.post(self.add_doctor_url, self.doctor_payload, follow=True)
        self.assertEqual(resp2.status_code, 200)
        self.assertTrue(Doctor.objects.filter(user__username='reusable_doc').exists())


class DoctorProfileTests(DoctorsBaseTestCase):
    """Tests for the doctor profile view (Mission 2B)."""

    def setUp(self):
        super().setUp()
        self.profile_url = reverse('doctors:profile')

    def test_only_doctors_can_access_profile_page(self):
        # Anonymous -> login redirect
        resp = self.client.get(self.profile_url)
        self.assertRedirects(resp, f'{self.login_url}?next={self.profile_url}',
                             fetch_redirect_response=False)

        # Patient -> 403
        self.client.force_login(self.patient_user)
        self.assertEqual(self.client.get(self.profile_url).status_code, 403)

        # Admin -> 403
        self.client.force_login(self.admin_user)
        self.assertEqual(self.client.get(self.profile_url).status_code, 403)

    def test_doctor_can_view_and_edit_profile(self):
        self.client.force_login(self.regular_doc_user)
        get_resp = self.client.get(self.profile_url)
        self.assertEqual(get_resp.status_code, 200)
        self.assertContains(get_resp, self.spec.name)

        post_resp = self.client.post(self.profile_url, {
            'qualification': 'MBBS, MD (Cardiology)',
            'consultation_fee': '750.00',
            'experience_years': '8',
        }, follow=True)
        self.assertEqual(post_resp.status_code, 200)

        self.regular_doctor.refresh_from_db()
        self.assertEqual(self.regular_doctor.qualification, 'MBBS, MD (Cardiology)')
        self.assertEqual(float(self.regular_doctor.consultation_fee), 750.00)
        self.assertEqual(self.regular_doctor.experience_years, 8)
        self.assertEqual(self.regular_doctor.specialization, self.spec)

    def test_negative_consultation_fee_rejected(self):
        self.client.force_login(self.regular_doc_user)
        resp = self.client.post(self.profile_url, {
            'qualification': 'MBBS',
            'consultation_fee': '-50.00',
            'experience_years': '3',
        })
        self.assertEqual(resp.status_code, 200)
        self.regular_doctor.refresh_from_db()
        self.assertEqual(float(self.regular_doctor.consultation_fee), 300.00)


class DoctorAvailabilityTests(DoctorsBaseTestCase):
    """Tests for weekly availability creation, validation, and role protection (Mission 2B)."""

    def setUp(self):
        super().setUp()
        self.availability_url = reverse('doctors:availability')

    def test_only_doctors_can_open_availability_page(self):
        """Anonymous users redirect to login; patients and admins get 403."""
        resp = self.client.get(self.availability_url)
        self.assertRedirects(resp, f'{self.login_url}?next={self.availability_url}',
                             fetch_redirect_response=False)

        self.client.force_login(self.patient_user)
        self.assertEqual(self.client.get(self.availability_url).status_code, 403)

        self.client.force_login(self.admin_user)
        self.assertEqual(self.client.get(self.availability_url).status_code, 403)

        self.client.force_login(self.regular_doc_user)
        doc_resp = self.client.get(self.availability_url)
        self.assertEqual(doc_resp.status_code, 200)
        self.assertContains(doc_resp, 'id="clockFace"')
        self.assertContains(doc_resp, 'id="amBtn"')
        self.assertContains(doc_resp, 'id="pmBtn"')

    def test_doctor_can_add_and_remove_availability(self):
        self.client.force_login(self.regular_doc_user)
        resp = self.client.post(self.availability_url, {
            'day_of_week': 0,  # Monday
            'start_time': '09:00',
            'end_time': '12:00',
        }, follow=True)
        self.assertEqual(resp.status_code, 200)
        slot = Availability.objects.get(doctor=self.regular_doctor, day_of_week=0)
        self.assertEqual(slot.start_time, time(9, 0))
        self.assertEqual(slot.end_time, time(12, 0))

        # Remove slot via POST
        delete_url = reverse('doctors:delete_availability', args=[slot.pk])
        del_resp = self.client.post(delete_url, follow=True)
        self.assertEqual(del_resp.status_code, 200)
        self.assertFalse(Availability.objects.filter(pk=slot.pk).exists())

    def test_doctor_cannot_delete_another_doctors_availability(self):
        other_slot = Availability.objects.create(
            doctor=self.head_doctor,
            day_of_week=1,
            start_time=time(10, 0),
            end_time=time(13, 0),
        )
        self.client.force_login(self.regular_doc_user)
        delete_url = reverse('doctors:delete_availability', args=[other_slot.pk])
        self.assertEqual(self.client.post(delete_url).status_code, 404)
        self.assertTrue(Availability.objects.filter(pk=other_slot.pk).exists())

    def test_end_time_not_after_start_time_rejected(self):
        """Equal or earlier end times must be rejected."""
        self.client.force_login(self.regular_doc_user)

        for bad_end in ('09:00', '08:00'):
            resp = self.client.post(self.availability_url, {
                'day_of_week': 0,
                'start_time': '09:00',
                'end_time': bad_end,
            })
            self.assertEqual(resp.status_code, 200)
            self.assertContains(resp, 'End time must be after start time.')
        self.assertEqual(Availability.objects.filter(doctor=self.regular_doctor).count(), 0)

    def test_overlapping_ranges_on_same_day_rejected(self):
        """Overlapping time blocks on the same day must be rejected."""
        Availability.objects.create(
            doctor=self.regular_doctor,
            day_of_week=2,  # Wednesday
            start_time=time(9, 0),
            end_time=time(12, 0),
        )
        self.client.force_login(self.regular_doc_user)

        overlapping_ranges = [
            ('09:00', '12:00'),  # exact duplicate
            ('10:00', '13:00'),  # overlaps tail
            ('08:00', '10:00'),  # overlaps head
            ('10:00', '11:00'),  # contained inside
            ('08:00', '14:00'),  # encloses existing
        ]
        for start, end in overlapping_ranges:
            resp = self.client.post(self.availability_url, {
                'day_of_week': 2,
                'start_time': start,
                'end_time': end,
            })
            self.assertEqual(resp.status_code, 200)
            self.assertContains(resp, 'overlaps with an existing slot')

        self.assertEqual(Availability.objects.filter(doctor=self.regular_doctor).count(), 1)

    def test_adjacent_and_different_day_ranges_allowed(self):
        """Back-to-back slots (12:00–14:00 after 09:00–12:00) and other days are allowed."""
        Availability.objects.create(
            doctor=self.regular_doctor,
            day_of_week=0,
            start_time=time(9, 0),
            end_time=time(12, 0),
        )
        self.client.force_login(self.regular_doc_user)

        # Adjacent slot on same day
        self.client.post(self.availability_url, {
            'day_of_week': 0,
            'start_time': '12:00',
            'end_time': '14:00',
        })
        # Same hours on another day
        self.client.post(self.availability_url, {
            'day_of_week': 1,
            'start_time': '09:00',
            'end_time': '12:00',
        })
        self.assertEqual(Availability.objects.filter(doctor=self.regular_doctor).count(), 3)


class DoctorListAndDashboardTests(DoctorsBaseTestCase):
    """Tests for patients' doctors list specialization filter and updated doctor dashboard."""

    def setUp(self):
        super().setUp()
        self.other_spec = Specialization.objects.exclude(pk=self.spec.pk).first()
        if not self.other_spec:
            self.other_spec = Specialization.objects.create(name='Neurologist')

        # Reassign regular_doctor to a second specialization so we can test filtering
        self.regular_doctor.specialization = self.other_spec
        self.regular_doctor.save()
        self.head_doc_user.first_name = 'Arvind'
        self.head_doc_user.last_name = 'Rathod'
        self.head_doc_user.save()
        self.regular_doc_user.first_name = 'Neha'
        self.regular_doc_user.last_name = 'Verma'
        self.regular_doc_user.save()

        self.list_url = reverse('doctors:list')

    def test_patient_can_view_all_doctors_and_filter_by_specialization(self):
        self.client.force_login(self.patient_user)

        # Unfiltered list shows both doctors
        all_resp = self.client.get(self.list_url)
        self.assertEqual(all_resp.status_code, 200)
        self.assertContains(all_resp, 'Dr. Arvind Rathod')
        self.assertContains(all_resp, 'Dr. Neha Verma')

        # Filtered by head doctor's specialization
        filtered_resp = self.client.get(self.list_url, {'specialization': self.spec.pk})
        self.assertEqual(filtered_resp.status_code, 200)
        self.assertContains(filtered_resp, 'Dr. Arvind Rathod')
        self.assertNotContains(filtered_resp, 'Dr. Neha Verma')

        # Filtered by regular doctor's specialization
        other_resp = self.client.get(self.list_url, {'specialization': self.other_spec.pk})
        self.assertEqual(other_resp.status_code, 200)
        self.assertContains(other_resp, 'Dr. Neha Verma')
        self.assertNotContains(other_resp, 'Dr. Arvind Rathod')

    def test_doctor_dashboard_shows_name_specialization_and_links(self):
        self.client.force_login(self.regular_doc_user)
        resp = self.client.get(reverse('accounts:dashboard'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Dr. Neha Verma')
        self.assertContains(resp, self.other_spec.name)
        self.assertContains(resp, reverse('doctors:profile'))
        self.assertContains(resp, reverse('doctors:availability'))
