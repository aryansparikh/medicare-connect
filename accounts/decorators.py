"""
accounts/decorators.py

Provides role_required(*roles) — a reusable decorator that protects
any view to a specific set of user roles.

Usage in any app's views.py:

    from accounts.decorators import role_required

    @role_required('doctor', 'admin')
    def my_view(request):
        ...

Behaviour:
  - Anonymous users  → redirected to LOGIN_URL (the login page).
  - Wrong role       → renders a friendly 403 page (templates/403.html).
  - Correct role     → view runs normally.
"""

from functools import wraps

from django.contrib.auth.decorators import login_required
from django.shortcuts import render


def role_required(*roles):
    """
    Decorator factory. Wrap any view with the allowed role(s).

        @role_required('patient')
        def patient_dashboard(request): ...

        @role_required('admin', 'doctor')
        def add_doctor(request): ...
    """
    def decorator(view_func):
        @wraps(view_func)
        @login_required          # anonymous → login page automatically
        def wrapper(request, *args, **kwargs):
            if request.user.role not in roles:
                # Render a friendly 403 page — HTTP status 403
                return render(request, '403.html', status=403)
            return view_func(request, *args, **kwargs)
        return wrapper
    return decorator
