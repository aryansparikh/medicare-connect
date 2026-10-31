"""
doctors/urls.py

URL patterns for the doctors app.
Included in the root urls.py under the 'doctors/' prefix.
"""

from django.urls import path
from . import views

app_name = 'doctors'

urlpatterns = [
    # Head doctor / admin: create a new doctor
    path('add/',                         views.add_doctor_view,    name='add_doctor'),

    # Doctor: view and edit own profile
    path('profile/',                     views.doctor_profile_view, name='profile'),

    # Doctor: manage weekly availability
    path('availability/',                views.availability_view,   name='availability'),
    path('availability/<int:pk>/delete/', views.delete_availability, name='delete_availability'),

    # Patient (and others): browse all doctors
    path('list/',                        views.doctor_list_view,    name='list'),
]
