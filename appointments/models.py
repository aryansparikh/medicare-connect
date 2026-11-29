"""
appointments/models.py

Appointment model matching the ER specification:
  - patient    FK -> patients.Patient
  - doctor     FK -> doctors.Doctor
  - appt_date  DateField
  - time_slot  TimeField (start of a 30-minute slot)
  - status     'scheduled' | 'completed' | 'cancelled'
  - created_at DateTimeField(auto_now_add=True)

UniqueConstraint(doctor, appt_date, time_slot) prevents double-booking at the
database level. Cancelled rows are reused if the slot is booked again later.
"""

from django.db import models
from django.utils import timezone

from doctors.models import Doctor
from patients.models import Patient


class Appointment(models.Model):
    """Represents a single 30-minute consultation slot between a patient and doctor."""

    SCHEDULED = 'scheduled'
    COMPLETED = 'completed'
    CANCELLED = 'cancelled'

    STATUS_CHOICES = [
        (SCHEDULED, 'Scheduled'),
        (COMPLETED, 'Completed'),
        (CANCELLED, 'Cancelled'),
    ]

    patient = models.ForeignKey(
        Patient,
        on_delete=models.CASCADE,
        related_name='appointments',
    )

    doctor = models.ForeignKey(
        Doctor,
        on_delete=models.CASCADE,
        related_name='appointments',
    )

    appt_date = models.DateField()
    time_slot = models.TimeField()

    status = models.CharField(
        max_length=12,
        choices=STATUS_CHOICES,
        default=SCHEDULED,
    )

    created_at = models.DateTimeField(auto_now_add=True)

    @property
    def is_upcoming(self):
        """Return True if this appointment's date and time are strictly in the future."""
        now = timezone.localtime(timezone.now())
        return self.appt_date > now.date() or (
            self.appt_date == now.date() and self.time_slot > now.time()
        )

    def __str__(self):
        return (
            f'{self.patient} with {self.doctor.display_name} '
            f'on {self.appt_date} at {self.time_slot:%H:%M} ({self.get_status_display()})'
        )

    class Meta:
        ordering = ['appt_date', 'time_slot']
        constraints = [
            models.UniqueConstraint(
                fields=['doctor', 'appt_date', 'time_slot'],
                name='unique_doctor_date_slot',
            )
        ]
