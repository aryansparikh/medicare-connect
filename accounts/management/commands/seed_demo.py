"""
accounts/management/commands/seed_demo.py

Populates the database with realistic demo data for presentation and viva testing:
  - 1 System Admin
  - 1 Head Doctor (Cardiologist) with weekly availability
  - 2 Doctors (Dermatologist & General Physician) with weekly availability
  - 3 Patients with complete medical profiles
  - Several appointments (past completed with invoices, upcoming scheduled, cancelled)
  - Paid and unpaid Billing records
  - AI Symptom check records

Safety constraints:
  - NEVER runs when settings.DEBUG is False.
  - Safe to run multiple times (idempotent; avoids duplicate records).
  - Prints all generated credentials clearly to stdout.
"""

from datetime import date, time, timedelta
from decimal import Decimal

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from accounts.models import User
from appointments.models import Appointment
from billing.models import Billing
from doctors.models import Availability, Doctor, Specialization
from patients.models import Patient
from prediction.models import SymptomRecord


class Command(BaseCommand):
    help = "Seed database with demo data (Admin, Doctors, Patients, Appointments, Billing, Predictions)."

    def handle(self, *args, **options):
        # 1. Enforce DEBUG mode safety check
        if not settings.DEBUG:
            raise CommandError("Refusing to seed demo data when DEBUG is False.")

        self.stdout.write(self.style.NOTICE("── Starting MediCare Connect Demo Seeding ──"))

        with transaction.atomic():
            # 2. Seed Admin
            admin_user, created = User.objects.get_or_create(
                username='admin_demo',
                defaults={
                    'first_name': 'System',
                    'last_name': 'Admin',
                    'email': 'admin@medicare.local',
                    'role': User.ADMIN,
                    'is_staff': True,
                    'is_superuser': True,
                },
            )
            admin_pass = 'AdminPass123!'
            admin_user.set_password(admin_pass)
            admin_user.save()

            # 3. Retrieve or create Specializations
            spec_cardio, _ = Specialization.objects.get_or_create(name='Cardiologist')
            spec_derma, _ = Specialization.objects.get_or_create(name='Dermatologist')
            spec_gp, _ = Specialization.objects.get_or_create(name='General Physician')

            # 4. Seed Doctors
            # Doctor 1: Head Doctor
            doc1_user, _ = User.objects.get_or_create(
                username='dr_rathod',
                defaults={
                    'first_name': 'Arvind',
                    'last_name': 'Rathod',
                    'email': 'rathod@medicare.local',
                    'role': User.DOCTOR,
                    'contact_no': '9820011223',
                },
            )
            doc_pass = 'DoctorPass123!'
            doc1_user.set_password(doc_pass)
            doc1_user.save()

            doc1, _ = Doctor.objects.get_or_create(
                user=doc1_user,
                defaults={
                    'specialization': spec_cardio,
                    'qualification': 'MBBS, MD (Cardiology), FACC',
                    'experience_years': 16,
                    'consultation_fee': Decimal('800.00'),
                    'is_head_doctor': True,
                    'must_change_password': False,
                },
            )
            doc1.is_head_doctor = True
            doc1.must_change_password = False
            doc1.save()

            # Doctor 2: Dermatologist
            doc2_user, _ = User.objects.get_or_create(
                username='dr_neha',
                defaults={
                    'first_name': 'Neha',
                    'last_name': 'Verma',
                    'email': 'neha@medicare.local',
                    'role': User.DOCTOR,
                    'contact_no': '9820044556',
                },
            )
            doc2_user.set_password(doc_pass)
            doc2_user.save()

            doc2, _ = Doctor.objects.get_or_create(
                user=doc2_user,
                defaults={
                    'specialization': spec_derma,
                    'qualification': 'MBBS, MD (Dermatology)',
                    'experience_years': 9,
                    'consultation_fee': Decimal('600.00'),
                    'is_head_doctor': False,
                    'must_change_password': False,
                },
            )
            doc2.must_change_password = False
            doc2.save()

            # Doctor 3: General Physician
            doc3_user, _ = User.objects.get_or_create(
                username='dr_rajesh',
                defaults={
                    'first_name': 'Rajesh',
                    'last_name': 'Sharma',
                    'email': 'rajesh@medicare.local',
                    'role': User.DOCTOR,
                    'contact_no': '9820077889',
                },
            )
            doc3_user.set_password(doc_pass)
            doc3_user.save()

            doc3, _ = Doctor.objects.get_or_create(
                user=doc3_user,
                defaults={
                    'specialization': spec_gp,
                    'qualification': 'MBBS, DNB (Internal Medicine)',
                    'experience_years': 12,
                    'consultation_fee': Decimal('500.00'),
                    'is_head_doctor': False,
                    'must_change_password': False,
                },
            )
            doc3.must_change_password = False
            doc3.save()

            # 5. Seed Weekly Availability for Doctors (Monday through Friday 09:00 - 13:00)
            for doc in [doc1, doc2, doc3]:
                for day in range(5):  # 0: Monday to 4: Friday
                    Availability.objects.get_or_create(
                        doctor=doc,
                        day_of_week=day,
                        start_time=time(9, 0),
                        end_time=time(13, 0),
                    )

            # 6. Seed Patients
            patient_pass = 'PatientPass123!'
            patients_data = [
                {
                    'username': 'patient_rahul',
                    'first_name': 'Rahul',
                    'last_name': 'Kumar',
                    'email': 'rahul@example.com',
                    'contact_no': '9811122233',
                    'age': 29,
                    'gender': 'M',
                    'address': 'Flat 402, Green Heights, Andheri West, Mumbai',
                    'medical_history': 'Seasonal pollen allergies, non-smoker.',
                },
                {
                    'username': 'patient_priya',
                    'first_name': 'Priya',
                    'last_name': 'Patel',
                    'email': 'priya@example.com',
                    'contact_no': '9811144455',
                    'age': 35,
                    'gender': 'F',
                    'address': 'B-12 Shanti Nagar, Bandra, Mumbai',
                    'medical_history': 'Mild hypertension under dietary control.',
                },
                {
                    'username': 'patient_amit',
                    'first_name': 'Amit',
                    'last_name': 'Singh',
                    'email': 'amit@example.com',
                    'contact_no': '9811166677',
                    'age': 48,
                    'gender': 'M',
                    'address': '104 Lakeview Apts, Powai, Mumbai',
                    'medical_history': 'Type-2 diabetic on oral medication.',
                },
            ]

            seeded_patients = []
            for p_info in patients_data:
                u, _ = User.objects.get_or_create(
                    username=p_info['username'],
                    defaults={
                        'first_name': p_info['first_name'],
                        'last_name': p_info['last_name'],
                        'email': p_info['email'],
                        'role': User.PATIENT,
                        'contact_no': p_info['contact_no'],
                    },
                )
                u.set_password(patient_pass)
                u.save()

                p_profile, _ = Patient.objects.get_or_create(
                    user=u,
                    defaults={
                        'age': p_info['age'],
                        'gender': p_info['gender'],
                        'address': p_info['address'],
                        'medical_history': p_info['medical_history'],
                    },
                )
                seeded_patients.append(p_profile)

            p_rahul, p_priya, p_amit = seeded_patients

            # 7. Seed Appointments & Invoices (past completed with invoices, upcoming scheduled, cancelled)
            now = timezone.localtime(timezone.now())
            today = now.date()

            # Past appointments (completed with Billing records)
            past_date_1 = today - timedelta(days=5)
            past_date_2 = today - timedelta(days=3)
            past_date_3 = today - timedelta(days=2)

            # Appointment 1: Completed, Paid
            appt1, _ = Appointment.objects.get_or_create(
                doctor=doc1,
                appt_date=past_date_1,
                time_slot=time(9, 30),
                defaults={'patient': p_rahul, 'status': Appointment.COMPLETED},
            )
            appt1.status = Appointment.COMPLETED
            appt1.save()
            Billing.objects.get_or_create(
                appointment=appt1,
                defaults={'amount': doc1.consultation_fee, 'payment_status': 'paid'},
            )

            # Appointment 2: Completed, Unpaid
            appt2, _ = Appointment.objects.get_or_create(
                doctor=doc2,
                appt_date=past_date_2,
                time_slot=time(10, 0),
                defaults={'patient': p_priya, 'status': Appointment.COMPLETED},
            )
            appt2.status = Appointment.COMPLETED
            appt2.save()
            Billing.objects.get_or_create(
                appointment=appt2,
                defaults={'amount': doc2.consultation_fee, 'payment_status': 'unpaid'},
            )

            # Appointment 3: Completed, Paid
            appt3, _ = Appointment.objects.get_or_create(
                doctor=doc3,
                appt_date=past_date_3,
                time_slot=time(11, 0),
                defaults={'patient': p_amit, 'status': Appointment.COMPLETED},
            )
            appt3.status = Appointment.COMPLETED
            appt3.save()
            Billing.objects.get_or_create(
                appointment=appt3,
                defaults={'amount': doc3.consultation_fee, 'payment_status': 'paid'},
            )

            # Upcoming appointments (scheduled)
            future_date_1 = today + timedelta(days=2)
            future_date_2 = today + timedelta(days=4)

            # Appointment 4: Upcoming scheduled
            appt4, _ = Appointment.objects.get_or_create(
                doctor=doc1,
                appt_date=future_date_1,
                time_slot=time(10, 30),
                defaults={'patient': p_rahul, 'status': Appointment.SCHEDULED},
            )

            # Appointment 5: Upcoming scheduled
            appt5, _ = Appointment.objects.get_or_create(
                doctor=doc2,
                appt_date=future_date_2,
                time_slot=time(11, 30),
                defaults={'patient': p_priya, 'status': Appointment.SCHEDULED},
            )

            # Appointment 6: Cancelled past appointment
            appt6, _ = Appointment.objects.get_or_create(
                doctor=doc3,
                appt_date=past_date_1,
                time_slot=time(12, 0),
                defaults={'patient': p_rahul, 'status': Appointment.CANCELLED},
            )

            # 8. Seed AI Symptom Check Records
            symptom_records_data = [
                {
                    'patient': p_rahul,
                    'symptoms': ['chest_pain', 'breathlessness', 'sweating'],
                    'predicted_disease': 'Heart attack',
                    'recommended_specialty': 'Cardiologist',
                },
                {
                    'patient': p_priya,
                    'symptoms': ['skin_rash', 'pus_filled_pimples', 'blackheads'],
                    'predicted_disease': 'Acne',
                    'recommended_specialty': 'Dermatologist',
                },
                {
                    'patient': p_amit,
                    'symptoms': ['chills', 'vomiting', 'high_fever', 'sweating', 'headache'],
                    'predicted_disease': 'Malaria',
                    'recommended_specialty': 'General Physician',
                },
            ]

            for s_data in symptom_records_data:
                # Avoid duplicate identical records
                if not SymptomRecord.objects.filter(
                    patient=s_data['patient'],
                    predicted_disease=s_data['predicted_disease'],
                ).exists():
                    SymptomRecord.objects.create(
                        patient=s_data['patient'],
                        symptoms=s_data['symptoms'],
                        predicted_disease=s_data['predicted_disease'],
                        recommended_specialty=s_data['recommended_specialty'],
                    )

        # 9. Print credentials and summary table
        self.stdout.write(self.style.SUCCESS("\n✓ Demo data seeded successfully!\n"))

        self.stdout.write(self.style.MIGRATE_HEADING("═════════════════════════════════════════════════════════════════════════"))
        self.stdout.write(self.style.MIGRATE_HEADING("                   DEMO ACCOUNTS & CREDENTIALS                           "))
        self.stdout.write(self.style.MIGRATE_HEADING("═════════════════════════════════════════════════════════════════════════"))
        self.stdout.write(f"{'Role':<15} | {'Username':<18} | {'Password':<18} | {'Name / Specialization'}")
        self.stdout.write("─────────────────────────────────────────────────────────────────────────")
        self.stdout.write(f"{'Admin':<15} | {'admin_demo':<18} | {admin_pass:<18} | System Admin")
        self.stdout.write(f"{'Head Doctor':<15} | {'dr_rathod':<18} | {doc_pass:<18} | Dr. Arvind Rathod (Cardiologist)")
        self.stdout.write(f"{'Doctor':<15} | {'dr_neha':<18} | {doc_pass:<18} | Dr. Neha Verma (Dermatologist)")
        self.stdout.write(f"{'Doctor':<15} | {'dr_rajesh':<18} | {doc_pass:<18} | Dr. Rajesh Sharma (General Physician)")
        self.stdout.write(f"{'Patient':<15} | {'patient_rahul':<18} | {patient_pass:<18} | Rahul Kumar")
        self.stdout.write(f"{'Patient':<15} | {'patient_priya':<18} | {patient_pass:<18} | Priya Patel")
        self.stdout.write(f"{'Patient':<15} | {'patient_amit':<18} | {patient_pass:<18} | Amit Singh")
        self.stdout.write(self.style.MIGRATE_HEADING("═════════════════════════════════════════════════════════════════════════\n"))
