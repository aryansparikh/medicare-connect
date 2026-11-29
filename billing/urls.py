"""
billing/urls.py

URL patterns for the billing app.
"""

from django.urls import path
from . import views

app_name = 'billing'

urlpatterns = [
    path('my/',                 views.patient_billing_view,   name='patient_list'),
    path('admin/',              views.admin_invoices_view,    name='admin_list'),
    path('<int:pk>/mark-paid/', views.mark_invoice_paid_view, name='mark_paid'),
]
