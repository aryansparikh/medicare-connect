"""
doctors/management/commands/create_head_doctor.py

Management command that creates a head doctor account.
Prompts interactively when run from CLI, or accepts command-line arguments.

Usage:
    python manage.py create_head_doctor
    python manage.py create_head_doctor --username dr_smith --password Pass123! ...

What it does:
  1. Collects credentials (username, password, name, email, contact_no).
  2. Selects a specialization.
  3. Collects qualification, consultation fee, experience years.
  4. Creates a User with role='doctor' and a Doctor with is_head_doctor=True.

This command (or createsuperuser) is the only way to create head doctors.
"""

import getpass
import re

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from doctors.models import Doctor, Specialization

User = get_user_model()


class Command(BaseCommand):
    help = 'Create the head doctor account (interactive or via flags).'

    def add_arguments(self, parser):
        parser.add_argument('--username', type=str, help='Doctor username')
        parser.add_argument('--password', type=str, help='Doctor password')
        parser.add_argument('--first-name', type=str, help='First name')
        parser.add_argument('--last-name', type=str, help='Last name')
        parser.add_argument('--email', type=str, help='Email address')
        parser.add_argument('--contact-no', type=str, default='', help='Contact number')
        parser.add_argument('--specialization', type=str, help='Specialization name')
        parser.add_argument('--qualification', type=str, help='Qualification (e.g. MBBS, MD)')
        parser.add_argument('--fee', type=float, help='Consultation fee')
        parser.add_argument('--experience', type=int, default=0, help='Years of experience')

    def handle(self, *args, **options):
        self.stdout.write(self.style.MIGRATE_HEADING('\n── Create Head Doctor ──\n'))

        # ── Username ──
        username = options.get('username')
        if not username:
            username = input('Username: ').strip()
        if not username:
            raise CommandError('Username cannot be empty.')
        if User.objects.filter(username=username).exists():
            raise CommandError(f"User '{username}' already exists.")

        # ── Names, email, phone ──
        first_name = options.get('first_name')
        if first_name is None:
            first_name = input('First name: ').strip()
        first_name = re.sub(r'^dr\.?\s*', '', first_name, flags=re.IGNORECASE).strip()

        last_name = options.get('last_name')
        if last_name is None:
            last_name = input('Last name: ').strip()
        last_name = re.sub(r'^dr\.?\s*', '', last_name, flags=re.IGNORECASE).strip()

        email = options.get('email')
        if email is None:
            email = input('Email address: ').strip()

        contact_no = options.get('contact_no') or ''
        if not contact_no and options.get('first_name') is None:
            contact_no = input('Phone number (optional): ').strip()

        # ── Password ──
        password = options.get('password')
        if not password:
            password = getpass.getpass('Password: ')
            password2 = getpass.getpass('Password (again): ')
            if password != password2:
                raise CommandError('Passwords do not match.')

        # ── Specialization ──
        spec_name = options.get('specialization')
        if spec_name:
            try:
                specialization = Specialization.objects.get(name__iexact=spec_name)
            except Specialization.DoesNotExist:
                raise CommandError(f"Specialization '{spec_name}' not found.")
        else:
            specs = list(Specialization.objects.order_by('name'))
            if not specs:
                raise CommandError(
                    'No specializations exist. Run migrations first (python manage.py migrate).'
                )

            self.stdout.write('\nAvailable specializations:')
            for i, spec in enumerate(specs, start=1):
                self.stdout.write(f'  {i}. {spec.name}')

            try:
                choice = int(input('\nEnter number: '))
                specialization = specs[choice - 1]
            except (ValueError, IndexError):
                raise CommandError('Invalid specialization choice.')

        # ── Doctor Profile Details ──
        qualification = options.get('qualification')
        if qualification is None:
            qualification = input('Qualification (e.g. MBBS, MD): ').strip()

        fee = options.get('fee')
        if fee is None:
            try:
                fee = float(input('Consultation fee (₹): '))
            except ValueError:
                raise CommandError('Consultation fee must be a number.')

        experience = options.get('experience')
        if experience is None:
            try:
                experience = int(input('Years of experience: '))
            except ValueError:
                raise CommandError('Experience must be a whole number.')

        # ── Atomic creation ──
        with transaction.atomic():
            user = User.objects.create_user(
                username   = username,
                password   = password,
                first_name = first_name,
                last_name  = last_name,
                email      = email,
                contact_no = contact_no,
                role       = User.DOCTOR,   # always role='doctor'
            )

            Doctor.objects.create(
                user             = user,
                specialization   = specialization,
                qualification    = qualification,
                consultation_fee = fee,
                experience_years = experience,
                is_head_doctor   = True,         # head doctor
                must_change_password = False,
            )

        self.stdout.write(self.style.SUCCESS(
            f"\n✓ Head doctor '{username}' created successfully."
        ))
