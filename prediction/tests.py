"""
prediction/tests.py

Comprehensive tests for the AI Disease Prediction app:
- Mission 5A:
  - Model prediction accuracy and mapping
  - Input validation (empty lists, None, unknown symptoms)
  - Specialization database integrity
  - Singleton model caching
  - train_model management command
- Mission 5B:
  - Disease-to-specialization fix (Chicken pox -> General Physician)
  - Symptom checker web page (searchable, categorized)
  - Selection validation (error on empty symptoms)
  - Result page with mandatory disclaimer
  - Emergency warnings (Heart attack & Paralysis trigger alert, Acne does not)
  - Pre-filtered specialist booking button
  - Patient history page and privacy (cannot view another patient's records)
  - Role-based access control (doctors and admins cannot open patient checker)
"""

import os
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from doctors.models import Doctor, Specialization
from patients.models import Patient
from prediction.models import SymptomRecord
from prediction.services import (
    DISEASE_SPECIALIZATION_MAP,
    DISCLAIMER_MESSAGE,
    EMERGENCY_ALERT_MESSAGE,
    EMERGENCY_DISEASES,
    MODEL_PATH,
    SYMPTOMS_PATH,
    get_model_and_symptoms,
    get_symptom_list,
    predict,
    reset_model_cache,
)

User = get_user_model()


class DiseasePredictionTests(TestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # Ensure model is trained and artifacts exist before running tests
        if not os.path.exists(MODEL_PATH) or not os.path.exists(SYMPTOMS_PATH):
            call_command('train_model')

    def test_predict_fungal_infection(self):
        """Known symptoms for Fungal infection return correct disease and Dermatologist."""
        symptoms = ['itching', 'skin_rash', 'nodal_skin_eruptions']
        disease, specialty = predict(symptoms)
        self.assertEqual(disease, 'Fungal infection')
        self.assertEqual(specialty, 'Dermatologist')

    def test_predict_acne(self):
        """Known symptoms for Acne return correct disease and Dermatologist."""
        symptoms = ['skin_rash', 'pus_filled_pimples', 'blackheads', 'scurring']
        disease, specialty = predict(symptoms)
        self.assertEqual(disease, 'Acne')
        self.assertEqual(specialty, 'Dermatologist')

    def test_predict_malaria(self):
        """Known symptoms for Malaria return correct disease and General Physician."""
        symptoms = ['chills', 'vomiting', 'high_fever', 'sweating', 'headache']
        disease, specialty = predict(symptoms)
        self.assertEqual(disease, 'Malaria')
        self.assertEqual(specialty, 'General Physician')

    def test_predict_heart_attack(self):
        """Known symptoms for Heart attack return correct disease and Cardiologist."""
        symptoms = ['chest_pain', 'breathlessness', 'sweating']
        disease, specialty = predict(symptoms)
        self.assertEqual(disease, 'Heart attack')
        self.assertEqual(specialty, 'Cardiologist')

    def test_predict_hypertension(self):
        """Known symptoms for Hypertension return correct disease and Cardiologist."""
        symptoms = ['headache', 'chest_pain', 'dizziness', 'loss_of_balance', 'lack_of_concentration']
        disease, specialty = predict(symptoms)
        self.assertEqual(disease, 'Hypertension')
        self.assertEqual(specialty, 'Cardiologist')

    def test_predict_migraine(self):
        """Known symptoms for Migraine return correct disease and Neurologist."""
        symptoms = ['headache', 'blurred_and_distorted_vision', 'excessive_hunger']
        disease, specialty = predict(symptoms)
        self.assertEqual(disease, 'Migraine')
        self.assertEqual(specialty, 'Neurologist')

    def test_predict_paralysis(self):
        """Known symptoms for Paralysis return correct disease and Neurologist."""
        symptoms = ['vomiting', 'headache', 'weakness_of_one_body_side', 'altered_sensorium']
        disease, specialty = predict(symptoms)
        self.assertEqual(disease, 'Paralysis (brain hemorrhage)')
        self.assertEqual(specialty, 'Neurologist')

    def test_predict_arthritis(self):
        """Known symptoms for Arthritis return correct disease and Orthopedist."""
        symptoms = ['muscle_weakness', 'stiff_neck', 'swelling_joints', 'painful_walking']
        disease, specialty = predict(symptoms)
        self.assertEqual(disease, 'Arthritis')
        self.assertEqual(specialty, 'Orthopedist')

    def test_predict_cervical_spondylosis(self):
        """Known symptoms for Cervical spondylosis return correct disease and Orthopedist."""
        symptoms = ['back_pain', 'weakness_in_limbs', 'neck_pain', 'loss_of_balance']
        disease, specialty = predict(symptoms)
        self.assertEqual(disease, 'Cervical spondylosis')
        self.assertEqual(specialty, 'Orthopedist')

    def test_predict_chicken_pox_maps_to_general_physician(self):
        """Mission 5B fix: Chicken pox now maps to General Physician."""
        symptoms = ['itching', 'skin_rash', 'fatigue', 'high_fever', 'red_spots_over_body']
        disease, specialty = predict(symptoms)
        self.assertEqual(disease, 'Chicken pox')
        self.assertEqual(specialty, 'General Physician')

    def test_predict_empty_list_rejected(self):
        """predict() raises ValueError when given an empty symptom list."""
        with self.assertRaises(ValueError) as ctx:
            predict([])
        self.assertIn("cannot be empty", str(ctx.exception).lower())

    def test_predict_none_rejected(self):
        """predict() raises ValueError when given None."""
        with self.assertRaises(ValueError) as ctx:
            predict(None)
        self.assertIn("cannot be empty", str(ctx.exception).lower())

    def test_predict_unknown_symptom_rejected(self):
        """predict() raises ValueError when given an unknown symptom name."""
        with self.assertRaises(ValueError) as ctx:
            predict(['fake_symptom_name_xyz'])
        self.assertIn("unknown symptom", str(ctx.exception).lower())

    def test_predict_mixed_valid_and_unknown_rejected(self):
        """predict() rejects input containing any unknown symptom even if others are valid."""
        with self.assertRaises(ValueError) as ctx:
            predict(['itching', 'not_a_real_symptom'])
        self.assertIn("unknown symptom", str(ctx.exception).lower())
        self.assertIn("not_a_real_symptom", str(ctx.exception))

    def test_every_mapped_specialization_exists_in_database(self):
        """Every specialization mapped to a disease must exist in the Specialization table."""
        db_specializations = set(Specialization.objects.values_list('name', flat=True))
        mapped_specializations = set(DISEASE_SPECIALIZATION_MAP.values())

        missing_specializations = mapped_specializations - db_specializations
        self.assertEqual(
            missing_specializations,
            set(),
            f"Mapped specializations missing from database: {missing_specializations}",
        )

    def test_symptom_list_matches_trained_features(self):
        """get_symptom_list() returns 50 ordered active symptoms."""
        symptoms = get_symptom_list()
        self.assertEqual(len(symptoms), 50)
        self.assertIn('itching', symptoms)
        self.assertIn('chest_pain', symptoms)
        self.assertIn('headache', symptoms)

    def test_model_singleton_caching(self):
        """get_model_and_symptoms() returns cached instances without re-reading disk."""
        m1, s1 = get_model_and_symptoms()
        m2, s2 = get_model_and_symptoms()
        self.assertIs(m1, m2)
        self.assertIs(s1, s2)

    def test_train_model_command_execution(self):
        """call_command('train_model') executes successfully and updates artifacts."""
        reset_model_cache()
        call_command('train_model')
        self.assertTrue(os.path.exists(MODEL_PATH))
        self.assertTrue(os.path.exists(SYMPTOMS_PATH))


class SymptomCheckerWebTests(TestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if not os.path.exists(MODEL_PATH) or not os.path.exists(SYMPTOMS_PATH):
            call_command('train_model')

    def setUp(self):
        # Patient 1
        self.pat_user1 = User.objects.create_user(
            username='pat1_checker',
            password='Password123!',
            role='patient',
            first_name='Rohan',
            last_name='Sharma',
        )
        self.patient1, _ = Patient.objects.get_or_create(user=self.pat_user1)

        # Patient 2
        self.pat_user2 = User.objects.create_user(
            username='pat2_checker',
            password='Password123!',
            role='patient',
            first_name='Ananya',
            last_name='Iyer',
        )
        self.patient2, _ = Patient.objects.get_or_create(user=self.pat_user2)

        # Doctor
        self.spec = Specialization.objects.filter(name='Cardiologist').first()
        if not self.spec:
            self.spec = Specialization.objects.create(name='Cardiologist')

        self.doc_user = User.objects.create_user(
            username='doc_checker',
            password='Password123!',
            role='doctor',
            first_name='Sunil',
            last_name='Gupta',
        )
        self.doctor = Doctor.objects.create(
            user=self.doc_user,
            specialization=self.spec,
            consultation_fee=600,
        )

        # Admin
        self.admin_user = User.objects.create_user(
            username='admin_checker',
            password='Password123!',
            role='admin',
        )

    def test_symptom_checker_page_renders_for_patient(self):
        """A logged-in patient can open the symptom checker page with 50 symptoms."""
        self.client.login(username='pat1_checker', password='Password123!')
        response = self.client.get(reverse('prediction:checker'))
        self.assertEqual(response.status_code, 200)
        content = response.content.decode()
        self.assertIn("AI Symptom Checker", content)
        self.assertIn("symptomSearch", content)
        self.assertIn("Skin &amp; External", content)
        self.assertIn("Skin rash", content)
        self.assertIn("name=\"symptoms\"", content)

    def test_selecting_no_symptoms_shows_error(self):
        """Submitting with no symptoms selected displays an error and saves no record."""
        self.client.login(username='pat1_checker', password='Password123!')
        initial_count = SymptomRecord.objects.count()
        response = self.client.post(reverse('prediction:checker'), data={'symptoms': []})
        self.assertEqual(response.status_code, 200)
        content = response.content.decode()
        self.assertIn("Please select at least one symptom.", content)
        self.assertEqual(SymptomRecord.objects.count(), initial_count)

    def test_symptom_record_is_saved_on_valid_submission(self):
        """Submitting valid symptoms creates a SymptomRecord and redirects to result page."""
        self.client.login(username='pat1_checker', password='Password123!')
        symptoms = ['itching', 'skin_rash', 'nodal_skin_eruptions']
        response = self.client.post(reverse('prediction:checker'), data={'symptoms': symptoms})

        self.assertEqual(SymptomRecord.objects.count(), 1)
        record = SymptomRecord.objects.first()
        self.assertEqual(record.patient, self.patient1)
        self.assertEqual(record.predicted_disease, 'Fungal infection')
        self.assertEqual(record.recommended_specialty, 'Dermatologist')
        self.assertEqual(record.symptoms, symptoms)

        # Redirects to result page for this record
        expected_url = reverse('prediction:result', kwargs={'pk': record.pk})
        self.assertRedirects(response, expected_url)

    def test_result_page_always_shows_disclaimer(self):
        """The result page always displays the mandatory medical disclaimer."""
        self.client.login(username='pat1_checker', password='Password123!')
        record = SymptomRecord.objects.create(
            patient=self.patient1,
            symptoms=['itching', 'skin_rash'],
            predicted_disease='Fungal infection',
            recommended_specialty='Dermatologist',
        )
        response = self.client.get(reverse('prediction:result', kwargs={'pk': record.pk}))
        self.assertEqual(response.status_code, 200)
        content = response.content.decode()
        self.assertIn(
            "Preliminary guidance only, not a medical diagnosis. Please consult a doctor.",
            content,
        )

    def test_emergency_alert_appears_for_heart_attack(self):
        """Predicted condition Heart attack triggers prominent emergency alert."""
        self.client.login(username='pat1_checker', password='Password123!')
        symptoms = ['chest_pain', 'breathlessness', 'sweating']
        response = self.client.post(
            reverse('prediction:checker'),
            data={'symptoms': symptoms},
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        content = response.content.decode()
        self.assertIn("Heart attack", content)
        self.assertIn("Urgent Medical Notice", content)
        self.assertIn(
            "This may be a medical emergency. If you have severe chest pain, sudden weakness on one side of the body, or trouble speaking, call 112 or go to the nearest hospital now.",
            content,
        )

    def test_emergency_alert_appears_for_paralysis(self):
        """Predicted condition Paralysis (brain hemorrhage) triggers prominent emergency alert."""
        self.client.login(username='pat1_checker', password='Password123!')
        symptoms = ['vomiting', 'headache', 'weakness_of_one_body_side', 'altered_sensorium']
        response = self.client.post(
            reverse('prediction:checker'),
            data={'symptoms': symptoms},
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        content = response.content.decode()
        self.assertIn("Paralysis (brain hemorrhage)", content)
        self.assertIn(
            "This may be a medical emergency. If you have severe chest pain, sudden weakness on one side of the body, or trouble speaking, call 112 or go to the nearest hospital now.",
            content,
        )

    def test_emergency_alert_does_not_appear_for_acne(self):
        """Non-emergency condition Acne does NOT trigger the emergency alert."""
        self.client.login(username='pat1_checker', password='Password123!')
        symptoms = ['skin_rash', 'pus_filled_pimples', 'blackheads', 'scurring']
        response = self.client.post(
            reverse('prediction:checker'),
            data={'symptoms': symptoms},
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        content = response.content.decode()
        self.assertIn("Acne", content)
        self.assertNotIn("This may be a medical emergency", content)

    def test_book_with_specialist_button_links_prefiltered(self):
        """Result page includes a booking button pre-filtered by recommended specialization."""
        self.client.login(username='pat1_checker', password='Password123!')
        record = SymptomRecord.objects.create(
            patient=self.patient1,
            symptoms=['chest_pain', 'breathlessness'],
            predicted_disease='Heart attack',
            recommended_specialty='Cardiologist',
        )
        response = self.client.get(reverse('prediction:result', kwargs={'pk': record.pk}))
        self.assertEqual(response.status_code, 200)
        content = response.content.decode()
        self.assertIn("Book with a Cardiologist", content)
        expected_booking_url = f"{reverse('appointments:book')}?specialization={self.spec.id}"
        self.assertIn(expected_booking_url, content)

    def test_patient_cannot_see_another_patient_records(self):
        """Patient 2 cannot access Patient 1's prediction result (returns 404)."""
        record1 = SymptomRecord.objects.create(
            patient=self.patient1,
            symptoms=['itching', 'skin_rash'],
            predicted_disease='Fungal infection',
            recommended_specialty='Dermatologist',
        )
        self.client.login(username='pat2_checker', password='Password123!')
        response = self.client.get(reverse('prediction:result', kwargs={'pk': record1.pk}))
        self.assertEqual(response.status_code, 404)

    def test_patient_history_page_shows_only_own_records(self):
        """History page lists only the logged-in patient's own records."""
        rec1 = SymptomRecord.objects.create(
            patient=self.patient1,
            symptoms=['itching', 'skin_rash'],
            predicted_disease='Fungal infection',
            recommended_specialty='Dermatologist',
        )
        rec2 = SymptomRecord.objects.create(
            patient=self.patient2,
            symptoms=['headache', 'dizziness'],
            predicted_disease='Hypertension',
            recommended_specialty='Cardiologist',
        )

        self.client.login(username='pat1_checker', password='Password123!')
        response = self.client.get(reverse('prediction:history'))
        self.assertEqual(response.status_code, 200)
        content = response.content.decode()
        self.assertIn("Fungal infection", content)
        self.assertNotIn("Hypertension", content)

    def test_doctor_cannot_open_symptom_checker(self):
        """Doctors are forbidden (403) from accessing the patient symptom checker."""
        self.client.login(username='doc_checker', password='Password123!')
        resp_get = self.client.get(reverse('prediction:checker'))
        self.assertEqual(resp_get.status_code, 403)

        resp_post = self.client.post(reverse('prediction:checker'), data={'symptoms': ['itching']})
        self.assertEqual(resp_post.status_code, 403)

        resp_hist = self.client.get(reverse('prediction:history'))
        self.assertEqual(resp_hist.status_code, 403)

    def test_admin_cannot_open_symptom_checker(self):
        """Admins are forbidden (403) from accessing the patient symptom checker."""
        self.client.login(username='admin_checker', password='Password123!')
        resp_get = self.client.get(reverse('prediction:checker'))
        self.assertEqual(resp_get.status_code, 403)

        resp_post = self.client.post(reverse('prediction:checker'), data={'symptoms': ['itching']})
        self.assertEqual(resp_post.status_code, 403)

        resp_hist = self.client.get(reverse('prediction:history'))
        self.assertEqual(resp_hist.status_code, 403)

    def test_anonymous_user_redirected_to_login(self):
        """Unauthenticated visitors are redirected to the login page."""
        response = self.client.get(reverse('prediction:checker'))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse('accounts:login'), response.url)
