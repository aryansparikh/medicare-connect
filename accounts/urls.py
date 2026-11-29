"""
accounts/urls.py

URL patterns for the accounts app.
Each role-specific dashboard has its own URL so role_required can be tested.
"""

from django.urls import path
from django.contrib.auth import views as auth_views
from . import views

app_name = 'accounts'

urlpatterns = [
    # ── Authentication ────────────────────────────────────────────────
    path('login/',           auth_views.LoginView.as_view(template_name='accounts/login.html'), name='login'),
    path('logout/',          views.logout_view,                                                  name='logout'),
    path('register/',        views.register_view,                                                name='register'),
    path('password-change/', views.password_change_view,                                         name='password_change'),

    # ── Role-aware dashboard (redirects internally by role) ───────────
    path('dashboard/',         views.dashboard_view,    name='dashboard'),

    # ── Per-role dashboards (each protected by role_required) ─────────
    # These URLs let us test 403 behaviour: a patient who GETs
    # /accounts/dashboard/doctor/ must receive a 403 response.
    path('dashboard/patient/', views.patient_dashboard, name='dashboard_patient'),
    path('dashboard/doctor/',  views.doctor_dashboard,  name='dashboard_doctor'),
    path('dashboard/admin/',   views.admin_dashboard,   name='dashboard_admin'),

    # ── Educational Health Tips (Mission 7A) ──────────────────────────
    path('health-tips/',       views.health_tips_view,  name='health_tips'),
]
