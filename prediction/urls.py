"""
prediction/urls.py

URL routes for the disease prediction app (Mission 5B).
"""

from django.urls import path
from . import views

app_name = 'prediction'

urlpatterns = [
    path('', views.symptom_checker_view, name='index'),
    path('checker/', views.symptom_checker_view, name='checker'),
    path('result/<int:pk>/', views.symptom_result_view, name='result'),
    path('history/', views.symptom_history_view, name='history'),
]
