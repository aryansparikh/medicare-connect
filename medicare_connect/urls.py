"""
medicare_connect/urls.py

Root URL configuration.
Each app owns its own urls.py; we include them here.
"""

from django.contrib import admin
from django.urls import path, include
from django.views.generic import RedirectView

urlpatterns = [
    # Django admin panel (superuser only)
    path('admin/', admin.site.urls),

    # Accounts: login, logout, register, dashboard
    path('accounts/', include('accounts.urls', namespace='accounts')),

    # Doctors: add doctor, profiles, availability
    path('doctors/', include('doctors.urls', namespace='doctors')),

    # Convenience redirect: / → /accounts/dashboard/
    path('', RedirectView.as_view(url='/accounts/dashboard/', permanent=False)),
]
