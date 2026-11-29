"""
billing/models.py

Billing model matching the ER specification:
  - appointment    1-to-1 -> appointments.Appointment
  - amount         DecimalField (doctor's consultation fee at completion time)
  - payment_status 'paid' | 'unpaid'
  - generated_on   DateTimeField(auto_now_add=True)
"""

from django.db import models

from appointments.models import Appointment


class Billing(models.Model):
    """Invoice generated automatically when an appointment is marked completed."""

    UNPAID = 'unpaid'
    PAID   = 'paid'

    PAYMENT_STATUS_CHOICES = [
        (UNPAID, 'Unpaid'),
        (PAID,   'Paid'),
    ]

    appointment = models.OneToOneField(
        Appointment,
        on_delete=models.CASCADE,
        related_name='billing',
    )

    amount = models.DecimalField(max_digits=8, decimal_places=2)

    payment_status = models.CharField(
        max_length=10,
        choices=PAYMENT_STATUS_CHOICES,
        default=UNPAID,
    )

    generated_on = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return (
            f'Invoice #{self.pk} – {self.appointment.patient} '
            f'(₹{self.amount}, {self.get_payment_status_display()})'
        )

    class Meta:
        ordering = ['-generated_on']
