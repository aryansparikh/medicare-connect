"""
appointments/urls.py

URL patterns for the appointments app.
"""

from django.urls import path
from . import views

app_name = 'appointments'

urlpatterns = [
    # Patient booking & confirmation (Mission 3A)
    path('book/',                  views.book_appointment_view,     name='book'),
    path('<int:pk>/confirmation/', views.booking_confirmation_view, name='confirmation'),

    # Patient appointment list & cancellation (Mission 3B)
    path('my/',                    views.patient_appointments_view, name='patient_list'),
    path('<int:pk>/cancel/',       views.cancel_appointment_view,   name='patient_cancel'),

    # Doctor appointment list & status update (Mission 3B)
    path('doctor/',                views.doctor_appointments_view,       name='doctor_list'),
    path('doctor/<int:pk>/status/', views.update_appointment_status_view, name='doctor_update_status'),
]
