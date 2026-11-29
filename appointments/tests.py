"""
appointments/tests.py

Tests for Mission 3A (appointments & booking):
  - Role access control: doctor, admin get 403; anonymous redirects to login
  - Slot generation: 30-min slots from availability, excluding booked & past slots
  - Pre-filtering booking page via ?specialization=<id>
  - Booking success -> redirects to confirmation showing doctor, date, time, status
  - Server-side rejection of past date/time ("Cannot book a past time")
  - Server-side rejection of outside availability ("Doctor not available at this time")
  - Server-side rejection of double booking ("Slot already booked")
  - Reuse of cancelled slot row (satisfies UniqueConstraint)
"""

from datetime import datetime, time, timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from appointments.models import Appointment
from appointments.services import get_free_slots
from doctors.models import Availability, Doctor, Specialization
from patients.models import Patient

User = get_user_model()


def next_weekday(weekday):
    """Return the next upcoming date (strictly >= tomorrow) with the given weekday (0=Mon..6=Sun)."""
    today = timezone.localtime(timezone.now()).date()
    days_ahead = (weekday - today.weekday()) % 7
    if days_ahead == 0:
        days_ahead = 7
    return today + timedelta(days=days_ahead)


class AppointmentBookingTests(TestCase):
    def setUp(self):
        self.spec1 = Specialization.objects.filter(name='Cardiologist').first()
        if not self.spec1:
            self.spec1 = Specialization.objects.create(name='Cardiologist')
        self.spec2 = Specialization.objects.filter(name='Neurologist').first()
        if not self.spec2:
            self.spec2 = Specialization.objects.create(name='Neurologist')

        # Patients
        self.patient_user1 = User.objects.create_user(
            username='patient1', password='Password123!',
            first_name='Priya', last_name='Patel', role=User.PATIENT,
        )
        self.patient1 = Patient.objects.create(user=self.patient_user1, age=28, gender='F')

        self.patient_user2 = User.objects.create_user(
            username='patient2', password='Password123!',
            first_name='Rohan', last_name='Mehta', role=User.PATIENT,
        )
        self.patient2 = Patient.objects.create(user=self.patient_user2, age=34, gender='M')

        # Doctors
        self.doc_user1 = User.objects.create_user(
            username='doc_cardio', password='Password123!',
            first_name='Arvind', last_name='Rathod', role=User.DOCTOR,
        )
        self.doctor1 = Doctor.objects.create(
            user=self.doc_user1,
            specialization=self.spec1,
            qualification='MBBS, MD',
            consultation_fee=600.00,
            experience_years=10,
        )

        self.doc_user2 = User.objects.create_user(
            username='doc_neuro', password='Password123!',
            first_name='Neha', last_name='Verma', role=User.DOCTOR,
        )
        self.doctor2 = Doctor.objects.create(
            user=self.doc_user2,
            specialization=self.spec2,
            qualification='MBBS, DM',
            consultation_fee=800.00,
            experience_years=8,
        )

        # Admin
        self.admin_user = User.objects.create_user(
            username='adm_booking', password='Password123!', role=User.ADMIN,
        )

        # Doctor1 works Mondays 09:00 - 11:00 -> 4 slots: 09:00, 09:30, 10:00, 10:30
        self.monday = next_weekday(0)
        self.tuesday = self.monday + timedelta(days=1)
        Availability.objects.create(
            doctor=self.doctor1,
            day_of_week=0,  # Monday
            start_time=time(9, 0),
            end_time=time(11, 0),
        )

        self.book_url = reverse('appointments:book')
        self.login_url = reverse('accounts:login')

    # ── Role protection ───────────────────────────────────────────────────────

    def test_doctor_and_admin_cannot_use_booking_page(self):
        # Anonymous -> login redirect
        anon_resp = self.client.get(self.book_url)
        self.assertRedirects(anon_resp, f'{self.login_url}?next={self.book_url}',
                             fetch_redirect_response=False)

        # Doctor -> 403 (GET and POST)
        self.client.force_login(self.doc_user1)
        self.assertEqual(self.client.get(self.book_url).status_code, 403)
        self.assertEqual(self.client.post(self.book_url, {}).status_code, 403)

        # Admin -> 403 (GET and POST)
        self.client.force_login(self.admin_user)
        self.assertEqual(self.client.get(self.book_url).status_code, 403)
        self.assertEqual(self.client.post(self.book_url, {}).status_code, 403)

    # ── Slot generation & pre-filtering ───────────────────────────────────────

    def test_get_free_slots_generates_30min_slots_and_excludes_booked_and_past(self):
        # Future Monday has all 4 slots
        slots = get_free_slots(self.doctor1, self.monday)
        self.assertEqual(slots, [time(9, 0), time(9, 30), time(10, 0), time(10, 30)])

        # Unavailable weekday (Tuesday) has no slots
        self.assertEqual(get_free_slots(self.doctor1, self.tuesday), [])

        # Past date has no slots
        yesterday = timezone.localtime(timezone.now()).date() - timedelta(days=1)
        self.assertEqual(get_free_slots(self.doctor1, yesterday), [])

        # Booked (scheduled) slot is excluded; cancelled slot remains free
        Appointment.objects.create(
            patient=self.patient1, doctor=self.doctor1,
            appt_date=self.monday, time_slot=time(9, 30), status=Appointment.SCHEDULED,
        )
        Appointment.objects.create(
            patient=self.patient2, doctor=self.doctor1,
            appt_date=self.monday, time_slot=time(10, 0), status=Appointment.CANCELLED,
        )
        self.assertEqual(
            get_free_slots(self.doctor1, self.monday),
            [time(9, 0), time(10, 0), time(10, 30)],
        )

    def test_get_free_slots_excludes_past_times_today(self):
        # Mock current local time to Monday at 09:45 AM
        tz = timezone.get_current_timezone()
        mocked_now = datetime.combine(self.monday, time(9, 45), tzinfo=tz)
        with patch('appointments.services.timezone.now', return_value=mocked_now):
            slots = get_free_slots(self.doctor1, self.monday)
            self.assertEqual(slots, [time(10, 0), time(10, 30)])

    def test_booking_page_prefilters_by_specialization_query_param(self):
        self.client.force_login(self.patient_user1)
        resp = self.client.get(self.book_url, {'specialization': self.spec1.pk})
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Dr. Arvind Rathod')
        self.assertNotContains(resp, 'Dr. Neha Verma')

    # ── Booking success & confirmation ────────────────────────────────────────

    def test_booking_success_redirects_to_confirmation_page(self):
        self.client.force_login(self.patient_user1)
        resp = self.client.post(self.book_url, {
            'specialization': self.spec1.pk,
            'doctor': self.doctor1.pk,
            'appt_date': self.monday.isoformat(),
            'time_slot': '09:00',
        })
        appt = Appointment.objects.get(
            patient=self.patient1,
            doctor=self.doctor1,
            appt_date=self.monday,
            time_slot=time(9, 0),
        )
        self.assertEqual(appt.status, Appointment.SCHEDULED)
        confirm_url = reverse('appointments:confirmation', args=[appt.pk])
        self.assertRedirects(resp, confirm_url)

        confirm_resp = self.client.get(confirm_url)
        self.assertEqual(confirm_resp.status_code, 200)
        self.assertContains(confirm_resp, 'Dr. Arvind Rathod')
        self.assertContains(confirm_resp, '09:00 AM')
        self.assertContains(confirm_resp, 'Scheduled')

        # Another patient cannot view patient1's confirmation page
        self.client.force_login(self.patient_user2)
        self.assertEqual(self.client.get(confirm_url).status_code, 404)

    # ── Server-side validation rules ──────────────────────────────────────────

    def test_past_date_rejected(self):
        self.client.force_login(self.patient_user1)
        # Find a past Monday
        past_monday = self.monday - timedelta(days=7)
        resp = self.client.post(self.book_url, {
            'specialization': self.spec1.pk,
            'doctor': self.doctor1.pk,
            'appt_date': past_monday.isoformat(),
            'time_slot': '09:00',
        })
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Cannot book a past time')
        self.assertEqual(Appointment.objects.count(), 0)

    def test_past_time_today_rejected(self):
        self.client.force_login(self.patient_user1)
        tz = timezone.get_current_timezone()
        mocked_now = datetime.combine(self.monday, time(9, 45), tzinfo=tz)
        with patch('appointments.services.timezone.now', return_value=mocked_now):
            resp = self.client.post(self.book_url, {
                'specialization': self.spec1.pk,
                'doctor': self.doctor1.pk,
                'appt_date': self.monday.isoformat(),
                'time_slot': '09:00',
            })
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Cannot book a past time')
        self.assertEqual(Appointment.objects.count(), 0)

    def test_outside_availability_rejected(self):
        self.client.force_login(self.patient_user1)

        # Wrong weekday (Tuesday — doctor has no availability)
        resp1 = self.client.post(self.book_url, {
            'specialization': self.spec1.pk,
            'doctor': self.doctor1.pk,
            'appt_date': self.tuesday.isoformat(),
            'time_slot': '09:00',
        })
        self.assertEqual(resp1.status_code, 200)
        self.assertContains(resp1, 'Doctor not available at this time')

        # Right weekday (Monday) but outside 09:00–11:00 window
        resp2 = self.client.post(self.book_url, {
            'specialization': self.spec1.pk,
            'doctor': self.doctor1.pk,
            'appt_date': self.monday.isoformat(),
            'time_slot': '14:00',
        })
        self.assertEqual(resp2.status_code, 200)
        self.assertContains(resp2, 'Doctor not available at this time')

        # Non-30-minute boundary inside the window
        resp3 = self.client.post(self.book_url, {
            'specialization': self.spec1.pk,
            'doctor': self.doctor1.pk,
            'appt_date': self.monday.isoformat(),
            'time_slot': '09:15',
        })
        self.assertEqual(resp3.status_code, 200)
        self.assertContains(resp3, 'Doctor not available at this time')
        self.assertEqual(Appointment.objects.count(), 0)

    def test_double_booking_rejected(self):
        # Patient 1 books Monday 09:30
        self.client.force_login(self.patient_user1)
        self.client.post(self.book_url, {
            'specialization': self.spec1.pk,
            'doctor': self.doctor1.pk,
            'appt_date': self.monday.isoformat(),
            'time_slot': '09:30',
        })

        # Patient 2 tries to book the exact same slot
        self.client.force_login(self.patient_user2)
        resp = self.client.post(self.book_url, {
            'specialization': self.spec1.pk,
            'doctor': self.doctor1.pk,
            'appt_date': self.monday.isoformat(),
            'time_slot': '09:30',
        })
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Slot already booked')
        self.assertEqual(Appointment.objects.count(), 1)
        self.assertEqual(Appointment.objects.first().patient, self.patient1)

    def test_cancelled_slot_is_reused_when_rebooked(self):
        # Pre-existing cancelled appointment in the slot
        cancelled_appt = Appointment.objects.create(
            patient=self.patient1,
            doctor=self.doctor1,
            appt_date=self.monday,
            time_slot=time(10, 0),
            status=Appointment.CANCELLED,
        )

        # Patient 2 books the same slot
        self.client.force_login(self.patient_user2)
        resp = self.client.post(self.book_url, {
            'specialization': self.spec1.pk,
            'doctor': self.doctor1.pk,
            'appt_date': self.monday.isoformat(),
            'time_slot': '10:00',
        })
        confirm_url = reverse('appointments:confirmation', args=[cancelled_appt.pk])
        self.assertRedirects(resp, confirm_url)

        # Still only 1 row in DB (reused), now scheduled for patient 2
        self.assertEqual(Appointment.objects.count(), 1)
        cancelled_appt.refresh_from_db()
        self.assertEqual(cancelled_appt.patient, self.patient2)
        self.assertEqual(cancelled_appt.status, Appointment.SCHEDULED)


class AppointmentManagementTests(TestCase):
    """Tests for Mission 3B: patient My Appointments + cancellation, doctor list + status updates."""

    def setUp(self):
        self.spec1 = Specialization.objects.filter(name='Cardiologist').first()
        if not self.spec1:
            self.spec1 = Specialization.objects.create(name='Cardiologist')
        self.spec2 = Specialization.objects.filter(name='Neurologist').first()
        if not self.spec2:
            self.spec2 = Specialization.objects.create(name='Neurologist')

        self.patient_user1 = User.objects.create_user(
            username='m3b_pat1', password='Password123!',
            first_name='Priya', last_name='Patel', role=User.PATIENT,
        )
        self.patient1 = Patient.objects.create(user=self.patient_user1, age=28, gender='F')

        self.patient_user2 = User.objects.create_user(
            username='m3b_pat2', password='Password123!',
            first_name='Rohan', last_name='Mehta', role=User.PATIENT,
        )
        self.patient2 = Patient.objects.create(user=self.patient_user2, age=34, gender='M')

        self.doc_user1 = User.objects.create_user(
            username='m3b_doc1', password='Password123!',
            first_name='Arvind', last_name='Rathod', role=User.DOCTOR,
        )
        self.doctor1 = Doctor.objects.create(
            user=self.doc_user1,
            specialization=self.spec1,
            qualification='MBBS, MD',
            consultation_fee=600.00,
        )

        self.doc_user2 = User.objects.create_user(
            username='m3b_doc2', password='Password123!',
            first_name='Neha', last_name='Verma', role=User.DOCTOR,
        )
        self.doctor2 = Doctor.objects.create(
            user=self.doc_user2,
            specialization=self.spec2,
            qualification='MBBS, DM',
            consultation_fee=800.00,
        )

        self.admin_user = User.objects.create_user(
            username='m3b_admin', password='Password123!', role=User.ADMIN,
        )

        today = timezone.localtime(timezone.now()).date()
        self.future_date = today + timedelta(days=3)
        self.past_date   = today - timedelta(days=3)

        self.p1_upcoming = Appointment.objects.create(
            patient=self.patient1, doctor=self.doctor1,
            appt_date=self.future_date, time_slot=time(10, 0),
            status=Appointment.SCHEDULED,
        )
        self.p1_past = Appointment.objects.create(
            patient=self.patient1, doctor=self.doctor1,
            appt_date=self.past_date, time_slot=time(10, 0),
            status=Appointment.SCHEDULED,
        )
        self.p2_upcoming = Appointment.objects.create(
            patient=self.patient2, doctor=self.doctor2,
            appt_date=self.future_date, time_slot=time(11, 0),
            status=Appointment.SCHEDULED,
        )

        self.patient_list_url = reverse('appointments:patient_list')
        self.doctor_list_url  = reverse('appointments:doctor_list')
        self.login_url        = reverse('accounts:login')

    # ── Patient list & cancellation ───────────────────────────────────────────

    def test_patient_sees_only_own_appointments_and_navbar_link(self):
        self.client.force_login(self.patient_user1)
        resp = self.client.get(self.patient_list_url)
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'My Appointments')
        self.assertContains(resp, 'Dr. Arvind Rathod')
        self.assertNotContains(resp, 'Dr. Neha Verma')

    def test_patient_cannot_see_or_cancel_another_patients_appointment(self):
        self.client.force_login(self.patient_user1)
        cancel_url = reverse('appointments:patient_cancel', args=[self.p2_upcoming.pk])
        resp = self.client.post(cancel_url)
        self.assertEqual(resp.status_code, 404)

        self.p2_upcoming.refresh_from_db()
        self.assertEqual(self.p2_upcoming.status, Appointment.SCHEDULED)

    def test_patient_can_cancel_own_upcoming_scheduled_appointment(self):
        self.client.force_login(self.patient_user1)
        cancel_url = reverse('appointments:patient_cancel', args=[self.p1_upcoming.pk])
        resp = self.client.post(cancel_url, follow=True)
        self.assertRedirects(resp, self.patient_list_url)

        self.p1_upcoming.refresh_from_db()
        self.assertEqual(self.p1_upcoming.status, Appointment.CANCELLED)

    def test_past_appointment_cannot_be_cancelled_by_patient_or_doctor(self):
        # Patient attempt
        self.client.force_login(self.patient_user1)
        resp = self.client.post(
            reverse('appointments:patient_cancel', args=[self.p1_past.pk]),
            follow=True,
        )
        self.assertContains(resp, 'Past appointments cannot be cancelled.')
        self.p1_past.refresh_from_db()
        self.assertEqual(self.p1_past.status, Appointment.SCHEDULED)

        # Doctor cancel attempt on past appointment
        self.client.force_login(self.doc_user1)
        doc_resp = self.client.post(
            reverse('appointments:doctor_update_status', args=[self.p1_past.pk]),
            {'status': Appointment.CANCELLED},
            follow=True,
        )
        self.assertContains(doc_resp, 'Past appointments cannot be cancelled.')
        self.p1_past.refresh_from_db()
        self.assertEqual(self.p1_past.status, Appointment.SCHEDULED)

    # ── Doctor list & status updates ──────────────────────────────────────────

    def test_doctor_sees_only_own_appointments_and_navbar_link(self):
        self.client.force_login(self.doc_user1)
        resp = self.client.get(self.doctor_list_url)
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, self.doctor_list_url)
        self.assertContains(resp, 'Priya Patel')
        self.assertNotContains(resp, 'Rohan Mehta')

    def test_doctor_cannot_change_another_doctors_appointment(self):
        self.client.force_login(self.doc_user1)
        status_url = reverse('appointments:doctor_update_status', args=[self.p2_upcoming.pk])
        resp = self.client.post(status_url, {'status': Appointment.COMPLETED})
        self.assertEqual(resp.status_code, 404)

        self.p2_upcoming.refresh_from_db()
        self.assertEqual(self.p2_upcoming.status, Appointment.SCHEDULED)

    def test_only_owning_doctor_can_change_status(self):
        status_url = reverse('appointments:doctor_update_status', args=[self.p1_upcoming.pk])

        # Anonymous -> login redirect
        anon = self.client.post(status_url, {'status': Appointment.COMPLETED})
        self.assertRedirects(anon, f'{self.login_url}?next={status_url}',
                             fetch_redirect_response=False)

        # Patient -> 403
        self.client.force_login(self.patient_user1)
        self.assertEqual(self.client.post(status_url, {'status': Appointment.COMPLETED}).status_code, 403)
        self.p1_upcoming.refresh_from_db()
        self.assertEqual(self.p1_upcoming.status, Appointment.SCHEDULED)

        # Admin -> 403
        self.client.force_login(self.admin_user)
        self.assertEqual(self.client.post(status_url, {'status': Appointment.COMPLETED}).status_code, 403)
        self.p1_upcoming.refresh_from_db()
        self.assertEqual(self.p1_upcoming.status, Appointment.SCHEDULED)

        # Other doctor -> 404
        self.client.force_login(self.doc_user2)
        self.assertEqual(self.client.post(status_url, {'status': Appointment.COMPLETED}).status_code, 404)
        self.p1_upcoming.refresh_from_db()
        self.assertEqual(self.p1_upcoming.status, Appointment.SCHEDULED)

        # Owning doctor marks upcoming appointment completed
        self.client.force_login(self.doc_user1)
        resp = self.client.post(status_url, {'status': Appointment.COMPLETED}, follow=True)
        self.assertRedirects(resp, self.doctor_list_url)
        self.p1_upcoming.refresh_from_db()
        self.assertEqual(self.p1_upcoming.status, Appointment.COMPLETED)

        # Re-updating a completed appointment is rejected
        resp2 = self.client.post(status_url, {'status': Appointment.CANCELLED}, follow=True)
        self.assertContains(resp2, 'Only scheduled appointments can be updated.')
        self.p1_upcoming.refresh_from_db()
        self.assertEqual(self.p1_upcoming.status, Appointment.COMPLETED)

    def test_owning_doctor_can_cancel_upcoming_and_complete_past(self):
        # Create another upcoming scheduled appointment for doctor1
        extra_upcoming = Appointment.objects.create(
            patient=self.patient2, doctor=self.doctor1,
            appt_date=self.future_date, time_slot=time(12, 0),
            status=Appointment.SCHEDULED,
        )
        self.client.force_login(self.doc_user1)

        # Doctor cancels upcoming scheduled appointment
        self.client.post(
            reverse('appointments:doctor_update_status', args=[extra_upcoming.pk]),
            {'status': Appointment.CANCELLED},
        )
        extra_upcoming.refresh_from_db()
        self.assertEqual(extra_upcoming.status, Appointment.CANCELLED)

        # Doctor marks past scheduled appointment as completed
        self.client.post(
            reverse('appointments:doctor_update_status', args=[self.p1_past.pk]),
            {'status': Appointment.COMPLETED},
        )
        self.p1_past.refresh_from_db()
        self.assertEqual(self.p1_past.status, Appointment.COMPLETED)

    def test_role_access_on_appointment_lists(self):
        # Doctor & admin get 403 on patient My Appointments
        self.client.force_login(self.doc_user1)
        self.assertEqual(self.client.get(self.patient_list_url).status_code, 403)
        self.client.force_login(self.admin_user)
        self.assertEqual(self.client.get(self.patient_list_url).status_code, 403)

        # Patient & admin get 403 on doctor Appointments
        self.client.force_login(self.patient_user1)
        self.assertEqual(self.client.get(self.doctor_list_url).status_code, 403)
        self.client.force_login(self.admin_user)
        self.assertEqual(self.client.get(self.doctor_list_url).status_code, 403)
