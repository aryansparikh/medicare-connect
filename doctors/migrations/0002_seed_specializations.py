"""
doctors/migrations/0002_seed_specializations.py

Data migration: inserts the six default specializations required by the spec.
Using get_or_create so re-running is safe (idempotent).
"""

from django.db import migrations


DEFAULT_SPECIALIZATIONS = [
    'General Physician',
    'Cardiologist',
    'Neurologist',
    'Dermatologist',
    'Orthopedist',
    'Pediatrician',
]


def seed_specializations(apps, schema_editor):
    Specialization = apps.get_model('doctors', 'Specialization')
    for name in DEFAULT_SPECIALIZATIONS:
        Specialization.objects.get_or_create(name=name)


def remove_specializations(apps, schema_editor):
    """Reverse: remove only the seeded defaults, leave any custom ones."""
    Specialization = apps.get_model('doctors', 'Specialization')
    Specialization.objects.filter(name__in=DEFAULT_SPECIALIZATIONS).delete()


class Migration(migrations.Migration):

    dependencies = [
        ('doctors', '0001_initial'),
    ]

    operations = [
        migrations.RunPython(seed_specializations, remove_specializations),
    ]
