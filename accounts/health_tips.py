"""
accounts/health_tips.py

Educational health tips, emergency warning signs, and disclaimers for patients (Mission 7A).
"""

from datetime import date
from django.utils import timezone


# 8 General Health Tips (titles added, exact body text preserved)
HEALTH_TIPS = [
    {
        'id': 1,
        'title': 'Stay Well Hydrated',
        'text': 'Drink water regularly through the day. Pale yellow urine is a simple sign that you are well hydrated.',
        'icon': 'bi-droplet-half',
        'badge': 'Hydration',
    },
    {
        'id': 2,
        'title': 'Get Adequate Rest',
        'text': 'Most adults need 7 to 9 hours of sleep a night. Keep a regular sleep time and avoid screens before bed.',
        'icon': 'bi-moon-stars',
        'badge': 'Sleep Health',
    },
    {
        'id': 3,
        'title': 'Engage in Regular Activity',
        'text': 'The World Health Organization recommends at least 150 minutes of moderate activity a week for adults, such as brisk walking.',
        'icon': 'bi-person-walking',
        'badge': 'Fitness',
    },
    {
        'id': 4,
        'title': 'Limit Daily Salt Intake',
        'text': 'The World Health Organization recommends less than 5 grams of salt (about one teaspoon) a day to help protect blood pressure.',
        'icon': 'bi-heart-pulse',
        'badge': 'Nutrition',
    },
    {
        'id': 5,
        'title': 'Practice Proper Hand Hygiene',
        'text': 'Wash your hands with soap for at least 20 seconds before eating and after using the toilet.',
        'icon': 'bi-hand-thumbs-up',
        'badge': 'Hygiene',
    },
    {
        'id': 6,
        'title': 'Check Blood Pressure Periodically',
        'text': 'High blood pressure often has no symptoms, so get it checked regularly.',
        'icon': 'bi-speedometer2',
        'badge': 'Prevention',
    },
    {
        'id': 7,
        'title': 'Use Antibiotics Responsibly',
        'text': 'Antibiotics do not work against colds or flu, which are caused by viruses. Take them only when a doctor prescribes them.',
        'icon': 'bi-capsule',
        'badge': 'Medication',
    },
    {
        'id': 8,
        'title': 'Prevent Vector-Borne Diseases',
        'text': 'Remove standing water around your home to reduce mosquito breeding, which helps prevent dengue and malaria.',
        'icon': 'bi-shield-check',
        'badge': 'Environment',
    },
]

# Mandatory health page disclaimer
HEALTH_DISCLAIMER = "General health information only, not medical advice."

# Warning signs for acute medical conditions
WARNING_SIGNS = {
    'heart_attack': {
        'title': 'Heart Attack',
        'text': 'chest pain or pressure, pain spreading to the arm, jaw or back, breathlessness, cold sweat, nausea. Call 112 immediately.',
        'action': 'Call 112 immediately.',
    },
    'stroke': {
        'title': 'Stroke (FAST)',
        'text': 'Face drooping, Arm weakness, Speech difficulty, Time to call 112 immediately.',
        'fast_acronym': [
            ('F', 'Face drooping'),
            ('A', 'Arm weakness'),
            ('S', 'Speech difficulty'),
            ('T', 'Time to call 112 immediately'),
        ],
        'action': 'Time to call 112 immediately.',
    },
    'emergency_strip': 'In an emergency call 112.',
}


def get_tip_of_the_day(target_date=None):
    """
    Selects one health tip based on the day of the year (1-366)
    so the displayed tip changes deterministically with each calendar day.
    """
    if target_date is None:
        target_date = timezone.localtime(timezone.now()).date()
    day_of_year = target_date.timetuple().tm_yday
    index = (day_of_year - 1) % len(HEALTH_TIPS)
    return HEALTH_TIPS[index]
