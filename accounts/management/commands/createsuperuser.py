"""
accounts/management/commands/createsuperuser.py

Overrides Django's built-in createsuperuser command so that any
superuser created through it automatically gets role='admin'.

This means the student can run:
    python manage.py createsuperuser
and the resulting account will have the correct role without any
extra manual step.

We simply call the parent command and then patch the role afterwards.
"""

from django.contrib.auth.management.commands import createsuperuser


class Command(createsuperuser.Command):
    """
    Extends the built-in createsuperuser to set role='admin' on
    the newly created superuser.
    """
    help = 'Create a superuser with role=admin (MediCare Connect override)'

    def handle(self, *args, **options):
        # Let Django create the superuser the normal way
        super().handle(*args, **options)

        # Now find the user that was just created and set role=admin.
        # The parent stores the username in options['username'] after
        # prompting, but the safest approach is to fetch the most
        # recently created superuser.
        UserModel = self.UserModel
        db = options.get('database', 'default')

        username_field = UserModel.USERNAME_FIELD
        username = options.get(username_field)

        if username:
            try:
                user = UserModel._default_manager.using(db).get(
                    **{username_field: username}
                )
                if user.role != 'admin':
                    user.role = 'admin'
                    user.save(update_fields=['role'])
                    self.stdout.write(
                        self.style.SUCCESS(f"Role set to 'admin' for user '{username}'.")
                    )
            except UserModel.DoesNotExist:
                pass   # non-interactive mode with --no-input may skip this
