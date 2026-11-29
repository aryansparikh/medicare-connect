"""
billing/models.py

Billing model matching the ER specification:
  - appointment    1-to-1 -> appointments.Appointment
  - amount         DecimalField (doctor's consultation fee at booking time)
  - payment_status 'unpaid' | 'paid' | 'refunded' | 'void'
  - payment_method 'upi' | 'card' | 'netbanking' | 'wallet' | 'cash' (blank until paid)
  - transaction_id CharField (blank until paid)
  - paid_at        DateTimeField (null until paid)
  - generated_on   DateTimeField(auto_now_add=True)
"""

from django.db import models

from appointments.models import Appointment


class Billing(models.Model):
    """Invoice generated automatically when an appointment is booked."""

    UNPAID   = 'unpaid'
    PAID     = 'paid'
    REFUNDED = 'refunded'
    VOID     = 'void'

    PAYMENT_STATUS_CHOICES = [
        (UNPAID,   'Unpaid'),
        (PAID,     'Paid'),
        (REFUNDED, 'Refunded'),
        (VOID,     'Void'),
    ]

    UPI        = 'upi'
    CARD       = 'card'
    NETBANKING = 'netbanking'
    WALLET     = 'wallet'
    CASH       = 'cash'

    PAYMENT_METHOD_CHOICES = [
        (UPI,        'UPI'),
        (CARD,       'Card'),
        (NETBANKING, 'Net Banking'),
        (WALLET,     'Wallet'),
        (CASH,       'Cash'),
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

    payment_method = models.CharField(
        max_length=20,
        choices=PAYMENT_METHOD_CHOICES,
        blank=True,
        default='',
    )

    transaction_id = models.CharField(
        max_length=100,
        blank=True,
        default='',
    )

    paid_at = models.DateTimeField(null=True, blank=True)

    generated_on = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return (
            f'Invoice #{self.pk} – {self.appointment.patient} '
            f'(₹{self.amount}, {self.get_payment_status_display()})'
        )

    class Meta:
        ordering = ['-generated_on']
