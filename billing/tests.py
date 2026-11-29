"""
billing/tests.py

Tests for Mission 4 (billing & automatic invoice generation):
  - Completing an appointment creates exactly one Billing record with
    amount == doctor.consultation_fee and payment_status == 'unpaid'
  - Completing twice does not create a second invoice
  - Cancelling an appointment does not create an invoice
  - Patient billing page shows only that patient's own invoices + total unpaid
  - Admin invoices page is admin-only and filters by paid/unpaid
  - Only admins can mark an invoice paid (403 for patient/doctor)
"""

from datetime import time, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from appointments.models import Appointment
from billing.models import Billing
from doctors.models import Doctor, Specialization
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

        self.future_date = timezone.localtime(timezone.now()).date() + timedelta(days=2)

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

        self.patient_billing_url = reverse('billing:patient_list')
        self.admin_billing_url   = reverse('billing:admin_list')
        self.login_url           = reverse('accounts:login')

    # ── Invoice generation on completion ──────────────────────────────────────

    def test_invoice_created_once_on_completion_and_amount_matches_fee(self):
        self.client.force_login(self.doc_user1)
        status_url = reverse('appointments:doctor_update_status', args=[self.appt1.pk])

        # Mark completed first time -> creates exactly one unpaid invoice matching fee
        resp = self.client.post(status_url, {'status': Appointment.COMPLETED}, follow=True)
        self.assertEqual(resp.status_code, 200)

        self.appt1.refresh_from_db()
        self.assertEqual(self.appt1.status, Appointment.COMPLETED)
        self.assertEqual(Billing.objects.filter(appointment=self.appt1).count(), 1)

        invoice = Billing.objects.get(appointment=self.appt1)
        self.assertEqual(invoice.amount, Decimal('650.00'))
        self.assertEqual(invoice.payment_status, Billing.UNPAID)

        # Marking completed a second time must not create a second invoice
        resp2 = self.client.post(status_url, {'status': Appointment.COMPLETED}, follow=True)
        self.assertContains(resp2, 'Only scheduled appointments can be updated.')
        self.assertEqual(Billing.objects.filter(appointment=self.appt1).count(), 1)

    def test_cancelling_appointment_does_not_create_invoice(self):
        self.client.force_login(self.doc_user1)
        status_url = reverse('appointments:doctor_update_status', args=[self.appt1.pk])
        self.client.post(status_url, {'status': Appointment.CANCELLED})

        self.appt1.refresh_from_db()
        self.assertEqual(self.appt1.status, Appointment.CANCELLED)
        self.assertFalse(Billing.objects.filter(appointment=self.appt1).exists())

    # ── Patient billing history isolation & total unpaid ──────────────────────

    def test_patient_sees_only_own_invoices_and_total_unpaid(self):
        # Paid invoice for patient 1 + unpaid invoice for patient 1
        appt1_paid = Appointment.objects.create(
            patient=self.patient1, doctor=self.doctor1,
            appt_date=self.future_date, time_slot=time(12, 0),
            status=Appointment.COMPLETED,
        )
        Billing.objects.create(
            appointment=appt1_paid, amount=Decimal('400.00'), payment_status=Billing.PAID,
        )
        Billing.objects.create(
            appointment=self.appt1, amount=Decimal('650.00'), payment_status=Billing.UNPAID,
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

        # Patient 1 sees own invoices & unpaid total, not patient 2's
        self.client.force_login(self.patient_user1)
        resp = self.client.get(self.patient_billing_url)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.context['total_unpaid'], Decimal('650.00'))
        self.assertContains(resp, '650.00')
        self.assertContains(resp, '400.00')
        self.assertNotContains(resp, '950.00')
        self.assertNotContains(resp, 'Dr. Neha Verma')

    # ── Admin invoices list, filters & mark-paid protection ───────────────────

    def test_only_admins_can_open_admin_invoices_and_filter_by_status(self):
        inv_unpaid = Billing.objects.create(
            appointment=self.appt1, amount=Decimal('650.00'), payment_status=Billing.UNPAID,
        )
        inv_paid = Billing.objects.create(
            appointment=self.appt2, amount=Decimal('950.00'), payment_status=Billing.PAID,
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

        # Admin sees all, and filters work
        self.client.force_login(self.admin_user)
        all_resp = self.client.get(self.admin_billing_url)
        self.assertEqual(all_resp.status_code, 200)
        self.assertContains(all_resp, f'#{inv_unpaid.pk}')
        self.assertContains(all_resp, f'#{inv_paid.pk}')

        unpaid_resp = self.client.get(self.admin_billing_url, {'status': 'unpaid'})
        self.assertEqual(unpaid_resp.status_code, 200)
        self.assertContains(unpaid_resp, f'#{inv_unpaid.pk}')
        self.assertNotContains(unpaid_resp, f'#{inv_paid.pk}')

        paid_resp = self.client.get(self.admin_billing_url, {'status': 'paid'})
        self.assertEqual(paid_resp.status_code, 200)
        self.assertContains(paid_resp, f'#{inv_paid.pk}')
        self.assertNotContains(paid_resp, f'#{inv_unpaid.pk}')

    def test_only_admins_can_mark_invoices_paid(self):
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

        # Admin -> marks invoice paid
        self.client.force_login(self.admin_user)
        resp = self.client.post(mark_url, follow=True)
        self.assertRedirects(resp, self.admin_billing_url)
        invoice.refresh_from_db()
        self.assertEqual(invoice.payment_status, Billing.PAID)
