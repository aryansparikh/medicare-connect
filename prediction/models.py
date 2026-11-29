"""
prediction/models.py

Models for the AI-assisted disease prediction app.
Stores records of patient symptom checks, predictions, and recommendations.
"""

from django.db import models
from patients.models import Patient
from prediction.services import get_symptom_label


class SymptomRecord(models.Model):
    """
    Stores a historical record of a patient's symptom check session,
    the model's predicted condition, and the recommended specialist.
    """
    patient = models.ForeignKey(
        Patient,
        on_delete=models.CASCADE,
        related_name='symptom_records',
        help_text='Patient who performed this symptom check',
    )
    symptoms = models.JSONField(
        help_text='List of symptom codes selected by the patient',
    )
    predicted_disease = models.CharField(
        max_length=120,
        help_text='Condition predicted by the machine learning model',
    )
    recommended_specialty = models.CharField(
        max_length=120,
        help_text='Medical specialization recommended for consultation',
    )
    created_at = models.DateTimeField(
        auto_now_add=True,
        help_text='Date and time when the symptom check was performed',
    )

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Symptom Record'
        verbose_name_plural = 'Symptom Records'

    def __str__(self):
        return f"{self.patient} - {self.predicted_disease} ({self.created_at.strftime('%Y-%m-%d %H:%M')})"

    @property
    def recommended_specialization(self):
        """Convenience alias for recommended_specialty."""
        return self.recommended_specialty

    @recommended_specialization.setter
    def recommended_specialization(self, value):
        self.recommended_specialty = value

    @property
    def symptoms_list(self):
        """Return symptoms as a clean Python list of strings."""
        if isinstance(self.symptoms, list):
            return self.symptoms
        if isinstance(self.symptoms, str):
            import json
            try:
                val = json.loads(self.symptoms)
                if isinstance(val, list):
                    return val
            except Exception:
                pass
            return [s.strip() for s in self.symptoms.split(',') if s.strip()]
        return []

    @property
    def symptoms_display(self):
        """Comma-separated string of human-readable symptom labels."""
        return ", ".join(get_symptom_label(s) for s in self.symptoms_list)

    @property
    def symptoms_labels(self):
        """List of human-readable symptom labels."""
        return [get_symptom_label(s) for s in self.symptoms_list]
