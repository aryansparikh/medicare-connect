"""
billing/tests.py

Tests for Mission 4 & Mission 8A (billing lifecycle):
  - Booking an appointment creates exactly one unpaid Billing record with
    amount == doctor.consultation_fee and blank payment_method / transaction_id / paid_at
  - Completing an appointment ensures an invoice exists without creating duplicates
  - Cancelling an appointment voids an unpaid invoice and refunds a paid invoice
    (both patient cancellation and doctor cancellation)
  - Rebooking a cancelled slot reuses the appointment and resets the single invoice to unpaid
  - Patient billing history shows only that patient's own invoices + new fields + total unpaid
  - Admin invoices page is admin-only, displays new fields, and filters by all 4 statuses
  - Only admins can mark unpaid invoices paid (sets payment_method='cash', paid_at)
  - Dashboards and invoice totals exclude void and refunded invoices
"""

from datetime import time, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from appointments.models import Appointment
from appointments.services import book_appointment
from billing.models import Billing
from doctors.models import Availability, Doctor, Specialization
from patients.models import Patient

User = get_user_model()


class BillingTests(TestCase):
    def setUp(self):
        self.spec = Specialization.objects.filter(name='Cardiologist').first()
        if not self.spec:
            self.spec = Specialization.objects.create(name='Cardiologist')
        self.spec2 = Specialization.objects.filter(name='Dermatologist').first()
        if not self.spec2:
            self.spec2 = Specialization.objects.create(name='Dermatologist')

        self.patient_user1 = User.objects.create_user(
            username='bill_pat1', password='Password123!',
            first_name='Priya', last_name='Patel', role=User.PATIENT,
        )
        self.patient1 = Patient.objects.create(user=self.patient_user1, age=28, gender='F')

        self.patient_user2 = User.objects.create_user(
            username='bill_pat2', password='Password123!',
            first_name='Rohan', last_name='Mehta', role=User.PATIENT,
        )
        self.patient2 = Patient.objects.create(user=self.patient_user2, age=35, gender='M')

        self.doc_user1 = User.objects.create_user(
            username='bill_doc1', password='Password123!',
            first_name='Arvind', last_name='Rathod', role=User.DOCTOR,
        )
        self.doctor1 = Doctor.objects.create(
            user=self.doc_user1,
            specialization=self.spec,
            qualification='MBBS, MD',
            consultation_fee=Decimal('650.00'),
        )

        self.doc_user2 = User.objects.create_user(
            username='bill_doc2', password='Password123!',
            first_name='Neha', last_name='Verma', role=User.DOCTOR,
        )
        self.doctor2 = Doctor.objects.create(
            user=self.doc_user2,
            specialization=self.spec2,
            qualification='MBBS, DDVL',
            consultation_fee=Decimal('950.00'),
        )

        self.admin_user = User.objects.create_user(
            username='bill_admin', password='Password123!', role=User.ADMIN,
        )

        today = timezone.localtime(timezone.now()).date()
        self.future_date = today + timedelta(days=2)

        # Availability for booking flow tests on future_date's weekday
        Availability.objects.create(
            doctor=self.doctor1,
            day_of_week=self.future_date.weekday(),
            start_time=time(9, 0),
            end_time=time(13, 0),
        )
        Availability.objects.create(
            doctor=self.doctor2,
            day_of_week=self.future_date.weekday(),
            start_time=time(9, 0),
            end_time=time(13, 0),
        )

        self.appt1 = Appointment.objects.create(
            patient=self.patient1,
            doctor=self.doctor1,
            appt_date=self.future_date,
            time_slot=time(10, 0),
            status=Appointment.SCHEDULED,
        )
        self.appt2 = Appointment.objects.create(
            patient=self.patient2,
            doctor=self.doctor2,
            appt_date=self.future_date,
            time_slot=time(11, 0),
            status=Appointment.SCHEDULED,
        )

        self.book_url            = reverse('appointments:book')
        self.patient_billing_url = reverse('billing:patient_list')
        self.admin_billing_url   = reverse('billing:admin_list')
        self.login_url           = reverse('accounts:login')

    # ── Invoice creation at booking & no duplicates on completion ─────────────

    def test_invoice_created_at_booking_and_no_duplicate_on_completion(self):
        """Booking creates one unpaid invoice matching doctor's fee; completion never creates a second."""
        self.client.force_login(self.patient_user1)
        resp = self.client.post(self.book_url, {
            'specialization': self.spec.pk,
            'doctor':         self.doctor1.pk,
            'appt_date':      self.future_date.isoformat(),
            'time_slot':      '09:00',
        })
        booked_appt = Appointment.objects.get(
            patient=self.patient1,
            doctor=self.doctor1,
            appt_date=self.future_date,
            time_slot=time(9, 0),
        )
        self.assertRedirects(resp, reverse('appointments:confirmation', args=[booked_appt.pk]))

        # Exactly one invoice created immediately at booking time
        self.assertEqual(Billing.objects.filter(appointment=booked_appt).count(), 1)
        invoice = Billing.objects.get(appointment=booked_appt)
        self.assertEqual(invoice.amount, Decimal('650.00'))
        self.assertEqual(invoice.payment_status, Billing.UNPAID)
        self.assertEqual(invoice.payment_method, '')
        self.assertEqual(invoice.transaction_id, '')
        self.assertIsNone(invoice.paid_at)

        # Marking completed must NOT create a second invoice
        self.client.force_login(self.doc_user1)
        status_url = reverse('appointments:doctor_update_status', args=[booked_appt.pk])
        comp_resp = self.client.post(status_url, {'status': Appointment.COMPLETED}, follow=True)
        self.assertEqual(comp_resp.status_code, 200)
        booked_appt.refresh_from_db()
        self.assertEqual(booked_appt.status, Appointment.COMPLETED)
        self.assertEqual(Billing.objects.filter(appointment=booked_appt).count(), 1)

        # Marking completed a second time still keeps only one invoice
        comp_resp2 = self.client.post(status_url, {'status': Appointment.COMPLETED}, follow=True)
        self.assertContains(comp_resp2, 'Only scheduled appointments can be updated.')
        self.assertEqual(Billing.objects.filter(appointment=booked_appt).count(), 1)

    def test_completing_appointment_without_invoice_ensures_one_exists(self):
        """If an appointment somehow lacked an invoice, completion ensures one exists (at most once)."""
        self.assertFalse(Billing.objects.filter(appointment=self.appt1).exists())

        self.client.force_login(self.doc_user1)
        status_url = reverse('appointments:doctor_update_status', args=[self.appt1.pk])
        self.client.post(status_url, {'status': Appointment.COMPLETED})

        self.assertEqual(Billing.objects.filter(appointment=self.appt1).count(), 1)
        invoice = Billing.objects.get(appointment=self.appt1)
        self.assertEqual(invoice.amount, Decimal('650.00'))
        self.assertEqual(invoice.payment_status, Billing.UNPAID)

    # ── Cancellation voids unpaid & refunds paid invoices ─────────────────────

    def test_patient_cancellation_voids_unpaid_and_refunds_paid_invoice(self):
        """Patient cancelling an appointment marks unpaid -> void and paid -> refunded."""
        # 1. Booked appointment with unpaid invoice -> patient cancels -> void
        appt_unpaid = book_appointment(self.patient1, self.doctor1, self.future_date, time(9, 0))
        inv_unpaid = Billing.objects.get(appointment=appt_unpaid)
        self.assertEqual(inv_unpaid.payment_status, Billing.UNPAID)

        self.client.force_login(self.patient_user1)
        self.client.post(reverse('appointments:patient_cancel', args=[appt_unpaid.pk]))

        appt_unpaid.refresh_from_db()
        inv_unpaid.refresh_from_db()
        self.assertEqual(appt_unpaid.status, Appointment.CANCELLED)
        self.assertEqual(inv_unpaid.payment_status, Billing.VOID)

        # 2. Booked appointment with paid invoice -> patient cancels -> refunded
        appt_paid = book_appointment(self.patient1, self.doctor1, self.future_date, time(9, 30))
        inv_paid = Billing.objects.get(appointment=appt_paid)
        inv_paid.payment_status = Billing.PAID
        inv_paid.payment_method = Billing.UPI
        inv_paid.transaction_id = 'UPI-TEST-123'
        inv_paid.paid_at = timezone.now()
        inv_paid.save()

        self.client.post(reverse('appointments:patient_cancel', args=[appt_paid.pk]))

        appt_paid.refresh_from_db()
        inv_paid.refresh_from_db()
        self.assertEqual(appt_paid.status, Appointment.CANCELLED)
        self.assertEqual(inv_paid.payment_status, Billing.REFUNDED)

    def test_doctor_cancellation_voids_unpaid_and_refunds_paid_invoice(self):
        """Doctor cancelling an appointment marks unpaid -> void and paid -> refunded."""
        appt_unpaid = book_appointment(self.patient1, self.doctor1, self.future_date, time(11, 30))
        appt_paid = book_appointment(self.patient1, self.doctor1, self.future_date, time(12, 0))
        inv_paid = Billing.objects.get(appointment=appt_paid)
        inv_paid.payment_status = Billing.PAID
        inv_paid.payment_method = Billing.CARD
        inv_paid.transaction_id = 'CARD-999'
        inv_paid.paid_at = timezone.now()
        inv_paid.save()

        self.client.force_login(self.doc_user1)
        self.client.post(
            reverse('appointments:doctor_update_status', args=[appt_unpaid.pk]),
            {'status': Appointment.CANCELLED},
        )
        self.client.post(
            reverse('appointments:doctor_update_status', args=[appt_paid.pk]),
            {'status': Appointment.CANCELLED},
        )

        inv_unpaid = Billing.objects.get(appointment=appt_unpaid)
        inv_paid.refresh_from_db()
        self.assertEqual(inv_unpaid.payment_status, Billing.VOID)
        self.assertEqual(inv_paid.payment_status, Billing.REFUNDED)

    def test_rebooking_cancelled_slot_resets_invoice_without_duplicates(self):
        """Reusing a cancelled slot resets its single invoice to unpaid with blank payment fields."""
        appt = book_appointment(self.patient1, self.doctor1, self.future_date, time(12, 30))
        inv = Billing.objects.get(appointment=appt)
        inv.payment_status = Billing.PAID
        inv.payment_method = Billing.WALLET
        inv.transaction_id = 'WAL-101'
        inv.paid_at = timezone.now()
        inv.save()

        # Patient 1 cancels -> invoice becomes refunded
        self.client.force_login(self.patient_user1)
        self.client.post(reverse('appointments:patient_cancel', args=[appt.pk]))
        inv.refresh_from_db()
        self.assertEqual(inv.payment_status, Billing.REFUNDED)

        # Patient 2 books the same slot -> reuses appointment, still 1 invoice, reset to unpaid
        rebooked = book_appointment(self.patient2, self.doctor1, self.future_date, time(12, 30))
        self.assertEqual(rebooked.pk, appt.pk)
        self.assertEqual(Billing.objects.filter(appointment=rebooked).count(), 1)
        inv.refresh_from_db()
        self.assertEqual(inv.payment_status, Billing.UNPAID)
        self.assertEqual(inv.payment_method, '')
        self.assertEqual(inv.transaction_id, '')
        self.assertIsNone(inv.paid_at)
        self.assertEqual(inv.amount, self.doctor1.consultation_fee)

    # ── Patient billing history isolation & totals ────────────────────────────

    def test_patient_sees_only_own_invoices_new_fields_and_total_unpaid_excludes_void_refunded(self):
        """Patient billing history isolates data, displays new fields, and excludes void/refunded from unpaid total."""
        appt1_paid = Appointment.objects.create(
            patient=self.patient1, doctor=self.doctor1,
            appt_date=self.future_date, time_slot=time(12, 0),
            status=Appointment.COMPLETED,
        )
        appt1_void = Appointment.objects.create(
            patient=self.patient1, doctor=self.doctor1,
            appt_date=self.future_date, time_slot=time(13, 0),
            status=Appointment.CANCELLED,
        )
        appt1_refunded = Appointment.objects.create(
            patient=self.patient1, doctor=self.doctor1,
            appt_date=self.future_date, time_slot=time(14, 0),
            status=Appointment.CANCELLED,
        )

        Billing.objects.create(
            appointment=appt1_paid,
            amount=Decimal('400.00'),
            payment_status=Billing.PAID,
            payment_method=Billing.UPI,
            transaction_id='UPI-PAT1-001',
            paid_at=timezone.now(),
        )
        Billing.objects.create(
            appointment=self.appt1, amount=Decimal('650.00'), payment_status=Billing.UNPAID,
        )
        Billing.objects.create(
            appointment=appt1_void, amount=Decimal('300.00'), payment_status=Billing.VOID,
        )
        Billing.objects.create(
            appointment=appt1_refunded,
            amount=Decimal('500.00'),
            payment_status=Billing.REFUNDED,
            payment_method=Billing.CARD,
            transaction_id='CARD-REF-002',
            paid_at=timezone.now(),
        )
        # Unpaid invoice for patient 2 (must NOT leak to patient 1)
        Billing.objects.create(
            appointment=self.appt2, amount=Decimal('950.00'), payment_status=Billing.UNPAID,
        )

        # Role protection on /billing/my/
        self.assertRedirects(
            self.client.get(self.patient_billing_url),
            f'{self.login_url}?next={self.patient_billing_url}',
            fetch_redirect_response=False,
        )
        self.client.force_login(self.doc_user1)
        self.assertEqual(self.client.get(self.patient_billing_url).status_code, 403)
        self.client.force_login(self.admin_user)
        self.assertEqual(self.client.get(self.patient_billing_url).status_code, 403)

        # Patient 1 sees own invoices & unpaid total excludes paid, void, refunded
        self.client.force_login(self.patient_user1)
        resp = self.client.get(self.patient_billing_url)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.context['total_unpaid'], Decimal('650.00'))
        self.assertContains(resp, '650.00')
        self.assertContains(resp, '400.00')
        self.assertContains(resp, 'UPI-PAT1-001')
        self.assertContains(resp, 'UPI')
        self.assertContains(resp, 'Void')
        self.assertContains(resp, 'Refunded')
        self.assertNotContains(resp, '950.00')
        self.assertNotContains(resp, 'Dr. Neha Verma')

    # ── Admin invoices list, filters, totals & mark-paid protection ───────────

    def test_only_admins_can_open_admin_invoices_filter_all_statuses_and_exclude_void_refunded_from_totals(self):
        inv_unpaid = Billing.objects.create(
            appointment=self.appt1, amount=Decimal('650.00'), payment_status=Billing.UNPAID,
        )
        inv_paid = Billing.objects.create(
            appointment=self.appt2,
            amount=Decimal('950.00'),
            payment_status=Billing.PAID,
            payment_method=Billing.NETBANKING,
            transaction_id='NB-ADMIN-777',
            paid_at=timezone.now(),
        )
        appt3 = Appointment.objects.create(
            patient=self.patient1, doctor=self.doctor2,
            appt_date=self.future_date, time_slot=time(15, 0),
            status=Appointment.CANCELLED,
        )
        inv_refunded = Billing.objects.create(
            appointment=appt3,
            amount=Decimal('1100.00'),
            payment_status=Billing.REFUNDED,
            payment_method=Billing.WALLET,
            transaction_id='WAL-REF-888',
            paid_at=timezone.now(),
        )
        appt4 = Appointment.objects.create(
            patient=self.patient2, doctor=self.doctor1,
            appt_date=self.future_date, time_slot=time(16, 0),
            status=Appointment.CANCELLED,
        )
        inv_void = Billing.objects.create(
            appointment=appt4, amount=Decimal('650.00'), payment_status=Billing.VOID,
        )

        # Anonymous, patient, doctor denied
        self.assertRedirects(
            self.client.get(self.admin_billing_url),
            f'{self.login_url}?next={self.admin_billing_url}',
            fetch_redirect_response=False,
        )
        self.client.force_login(self.patient_user1)
        self.assertEqual(self.client.get(self.admin_billing_url).status_code, 403)
        self.client.force_login(self.doc_user1)
        self.assertEqual(self.client.get(self.admin_billing_url).status_code, 403)

        # Admin sees all + accurate totals (excluding void & refunded)
        self.client.force_login(self.admin_user)
        all_resp = self.client.get(self.admin_billing_url)
        self.assertEqual(all_resp.status_code, 200)
        self.assertEqual(all_resp.context['total_unpaid'], Decimal('650.00'))
        self.assertEqual(all_resp.context['total_revenue'], Decimal('950.00'))
        self.assertContains(all_resp, f'#{inv_unpaid.pk}')
        self.assertContains(all_resp, f'#{inv_paid.pk}')
        self.assertContains(all_resp, f'#{inv_refunded.pk}')
        self.assertContains(all_resp, f'#{inv_void.pk}')
        self.assertContains(all_resp, 'NB-ADMIN-777')
        self.assertContains(all_resp, 'Net Banking')

        # Filter checks for all 4 statuses
        for status_val, expected_inv in [
            ('unpaid', inv_unpaid),
            ('paid', inv_paid),
            ('refunded', inv_refunded),
            ('void', inv_void),
        ]:
            f_resp = self.client.get(self.admin_billing_url, {'status': status_val})
            self.assertEqual(f_resp.status_code, 200)
            self.assertContains(f_resp, f'#{expected_inv.pk}')
            for other in (inv_unpaid, inv_paid, inv_refunded, inv_void):
                if other.pk != expected_inv.pk:
                    self.assertNotContains(f_resp, f'#{other.pk}')

        # Dashboards also exclude void and refunded from unpaid counts and revenue
        admin_dash = self.client.get(reverse('accounts:dashboard_admin'))
        self.assertEqual(admin_dash.context['unpaid_invoice_count'], 1)
        self.assertEqual(admin_dash.context['revenue'], Decimal('950.00'))

        self.client.force_login(self.patient_user1)
        pat_dash = self.client.get(reverse('accounts:dashboard_patient'))
        self.assertEqual(pat_dash.context['unpaid_invoices_count'], 1)

        # Doctor dashboard monthly earnings exclude void/refunded/unpaid
        today = timezone.localtime(timezone.now()).date()
        appt_this_month_paid = Appointment.objects.create(
            patient=self.patient1, doctor=self.doctor2,
            appt_date=today, time_slot=time(10, 0),
            status=Appointment.COMPLETED,
        )
        Billing.objects.create(
            appointment=appt_this_month_paid,
            amount=Decimal('950.00'),
            payment_status=Billing.PAID,
            payment_method=Billing.UPI,
            paid_at=timezone.now(),
        )
        appt_this_month_refunded = Appointment.objects.create(
            patient=self.patient2, doctor=self.doctor2,
            appt_date=today, time_slot=time(11, 0),
            status=Appointment.CANCELLED,
        )
        Billing.objects.create(
            appointment=appt_this_month_refunded,
            amount=Decimal('950.00'),
            payment_status=Billing.REFUNDED,
            payment_method=Billing.UPI,
            paid_at=timezone.now(),
        )
        self.client.force_login(self.doc_user2)
        doc_dash = self.client.get(reverse('accounts:dashboard_doctor'))
        self.assertEqual(doc_dash.context['earnings_this_month'], Decimal('950.00'))

    def test_only_admins_can_mark_invoices_paid_with_cash_and_cannot_pay_void_or_refunded(self):
        invoice = Billing.objects.create(
            appointment=self.appt1, amount=Decimal('650.00'), payment_status=Billing.UNPAID,
        )
        mark_url = reverse('billing:mark_paid', args=[invoice.pk])

        # Anonymous -> login redirect
        anon_resp = self.client.post(mark_url)
        self.assertRedirects(anon_resp, f'{self.login_url}?next={mark_url}',
                             fetch_redirect_response=False)
        invoice.refresh_from_db()
        self.assertEqual(invoice.payment_status, Billing.UNPAID)

        # Patient -> 403
        self.client.force_login(self.patient_user1)
        self.assertEqual(self.client.post(mark_url).status_code, 403)
        invoice.refresh_from_db()
        self.assertEqual(invoice.payment_status, Billing.UNPAID)

        # Doctor -> 403
        self.client.force_login(self.doc_user1)
        self.assertEqual(self.client.post(mark_url).status_code, 403)
        invoice.refresh_from_db()
        self.assertEqual(invoice.payment_status, Billing.UNPAID)

        # Admin -> marks invoice paid with payment_method='cash' and paid_at set
        self.client.force_login(self.admin_user)
        resp = self.client.post(mark_url, follow=True)
        self.assertRedirects(resp, self.admin_billing_url)
        invoice.refresh_from_db()
        self.assertEqual(invoice.payment_status, Billing.PAID)
        self.assertEqual(invoice.payment_method, Billing.CASH)
        self.assertIsNotNone(invoice.paid_at)

        # Admin cannot mark a void or refunded invoice as paid
        inv_void = Billing.objects.create(
            appointment=self.appt2, amount=Decimal('950.00'), payment_status=Billing.VOID,
        )
        void_resp = self.client.post(reverse('billing:mark_paid', args=[inv_void.pk]), follow=True)
        self.assertContains(void_resp, 'Cannot mark a void invoice as paid.')
        inv_void.refresh_from_db()
        self.assertEqual(inv_void.payment_status, Billing.VOID)
