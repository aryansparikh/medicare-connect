"""
doctors/middleware.py

ForcePasswordChangeMiddleware

When a doctor logs in for the first time, their Doctor.must_change_password
flag is True.  This middleware intercepts every request for such a doctor
and redirects them to the password-change page until they comply.

All other paths (logout, admin, static files) are exempt so the doctor is
never locked out completely.
"""

from django.shortcuts import redirect

# Paths the middleware will NOT intercept (to avoid redirect loops)
EXEMPT_PREFIXES = (
    '/accounts/password-change',   # the change-password page itself
    '/accounts/logout',            # let the doctor log out if needed
    '/admin/',                     # Django admin has its own auth
    '/static/',                    # static assets
)


class ForcePasswordChangeMiddleware:
    """
    Placed after AuthenticationMiddleware in settings.MIDDLEWARE so that
    request.user is already populated when __call__ runs.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        # Only act for authenticated doctors
        if (
            request.user.is_authenticated
            and request.user.role == 'doctor'
            and not any(request.path.startswith(p) for p in EXEMPT_PREFIXES)
        ):
            try:
                if request.user.doctor_profile.must_change_password:
                    return redirect('/accounts/password-change/')
            except Exception:
                # Doctor profile may not exist yet (e.g. in tests) — skip
                pass

        return self.get_response(request)
