"""
Disease Prediction Service
Loads the pre-trained machine learning model and maps predicted diseases
to hospital medical specializations.
"""

import os
import joblib
import pandas as pd
from django.conf import settings

# Mapping of the 12 selected diseases to the hospital's seeded specializations
DISEASE_SPECIALIZATION_MAP = {
    'Fungal infection': 'Dermatologist',
    'Acne': 'Dermatologist',
    'Malaria': 'General Physician',
    'Typhoid': 'General Physician',
    'Dengue': 'General Physician',
    'Heart attack': 'Cardiologist',
    'Hypertension': 'Cardiologist',
    'Migraine': 'Neurologist',
    'Paralysis (brain hemorrhage)': 'Neurologist',
    'Arthritis': 'Orthopedist',
    'Cervical spondylosis': 'Orthopedist',
    'Chicken pox': 'General Physician',
}

# Emergency diseases requiring immediate medical intervention
EMERGENCY_DISEASES = [
    'Heart attack',
    'Paralysis (brain hemorrhage)',
]

EMERGENCY_ALERT_MESSAGE = (
    "This may be a medical emergency. If you have severe chest pain, sudden "
    "weakness on one side of the body, or trouble speaking, call 112 or go to the nearest hospital now."
)

DISCLAIMER_MESSAGE = (
    "Preliminary guidance only, not a medical diagnosis. Please consult a doctor."
)

# Clean, human-readable labels for the 50 model symptoms
SYMPTOM_LABELS = {
    'itching': 'Itching',
    'skin_rash': 'Skin rash',
    'nodal_skin_eruptions': 'Nodal skin eruptions',
    'chills': 'Chills',
    'joint_pain': 'Joint pain',
    'acidity': 'Acidity',
    'vomiting': 'Vomiting',
    'fatigue': 'Fatigue',
    'lethargy': 'Lethargy',
    'high_fever': 'High fever',
    'breathlessness': 'Breathlessness',
    'sweating': 'Sweating',
    'indigestion': 'Indigestion',
    'headache': 'Headache',
    'nausea': 'Nausea',
    'loss_of_appetite': 'Loss of appetite',
    'pain_behind_the_eyes': 'Pain behind the eyes',
    'back_pain': 'Back pain',
    'constipation': 'Constipation',
    'abdominal_pain': 'Abdominal pain',
    'diarrhoea': 'Diarrhoea',
    'mild_fever': 'Mild fever',
    'swelled_lymph_nodes': 'Swelled lymph nodes',
    'malaise': 'Malaise',
    'blurred_and_distorted_vision': 'Blurred and distorted vision',
    'chest_pain': 'Chest pain',
    'weakness_in_limbs': 'Weakness in limbs',
    'neck_pain': 'Neck pain',
    'dizziness': 'Dizziness',
    'excessive_hunger': 'Excessive hunger',
    'muscle_weakness': 'Muscle weakness',
    'stiff_neck': 'Stiff neck',
    'swelling_joints': 'Swelling joints',
    'movement_stiffness': 'Movement stiffness',
    'loss_of_balance': 'Loss of balance',
    'weakness_of_one_body_side': 'Weakness of one body side',
    'toxic_look_(typhos)': 'Toxic look (typhos)',
    'depression': 'Depression',
    'irritability': 'Irritability',
    'muscle_pain': 'Muscle pain',
    'altered_sensorium': 'Altered sensorium',
    'red_spots_over_body': 'Red spots over body',
    'belly_pain': 'Belly pain',
    'dischromic _patches': 'Dischromic patches',
    'lack_of_concentration': 'Lack of concentration',
    'visual_disturbances': 'Visual disturbances',
    'painful_walking': 'Painful walking',
    'pus_filled_pimples': 'Pus-filled pimples',
    'blackheads': 'Blackheads',
    'scurring': 'Scurring',
}

# Intuitive body area and clinical categories for user-friendly UI presentation
SYMPTOM_CATEGORIES = {
    'Skin & External': [
        'itching',
        'skin_rash',
        'nodal_skin_eruptions',
        'dischromic _patches',
        'pus_filled_pimples',
        'blackheads',
        'scurring',
        'red_spots_over_body',
    ],
    'General & Fever': [
        'chills',
        'high_fever',
        'mild_fever',
        'sweating',
        'fatigue',
        'lethargy',
        'malaise',
        'toxic_look_(typhos)',
    ],
    'Head, Eyes & Neurological': [
        'headache',
        'dizziness',
        'loss_of_balance',
        'pain_behind_the_eyes',
        'blurred_and_distorted_vision',
        'visual_disturbances',
        'altered_sensorium',
        'lack_of_concentration',
        'depression',
        'irritability',
    ],
    'Chest & Respiratory': [
        'chest_pain',
        'breathlessness',
    ],
    'Stomach & Digestive': [
        'acidity',
        'vomiting',
        'indigestion',
        'nausea',
        'loss_of_appetite',
        'constipation',
        'abdominal_pain',
        'diarrhoea',
        'belly_pain',
        'excessive_hunger',
    ],
    'Muscles, Bones & Joints': [
        'joint_pain',
        'back_pain',
        'neck_pain',
        'weakness_in_limbs',
        'muscle_weakness',
        'stiff_neck',
        'swelling_joints',
        'movement_stiffness',
        'weakness_of_one_body_side',
        'muscle_pain',
        'painful_walking',
        'swelled_lymph_nodes',
    ],
}

# Paths to trained model artifacts
MODEL_DIR = os.path.join(settings.BASE_DIR, 'prediction', 'model')
MODEL_PATH = os.path.join(MODEL_DIR, 'model.pkl')
SYMPTOMS_PATH = os.path.join(MODEL_DIR, 'symptoms.pkl')

# In-memory singleton cache
_MODEL = None
_SYMPTOMS = None


def get_model_and_symptoms():
    """
    Load the trained RandomForest model and symptom feature list once.
    Uses in-memory caching to prevent repeated disk I/O.
    """
    global _MODEL, _SYMPTOMS
    if _MODEL is None or _SYMPTOMS is None:
        if not os.path.exists(MODEL_PATH) or not os.path.exists(SYMPTOMS_PATH):
            raise FileNotFoundError(
                f"Model or symptoms file not found at {MODEL_DIR}. "
                "Please run 'python manage.py train_model' first."
            )
        _MODEL = joblib.load(MODEL_PATH)
        _SYMPTOMS = joblib.load(SYMPTOMS_PATH)
    return _MODEL, _SYMPTOMS


def reset_model_cache():
    """Clear cached model and symptoms (useful after re-training)."""
    global _MODEL, _SYMPTOMS
    _MODEL = None
    _SYMPTOMS = None


def get_symptom_list():
    """Return the ordered list of symptoms recognized by the model."""
    _, symptoms = get_model_and_symptoms()
    return list(symptoms)


def get_symptom_label(symptom_code):
    """Return clean human-readable label for a symptom identifier."""
    if symptom_code in SYMPTOM_LABELS:
        return SYMPTOM_LABELS[symptom_code]
    return symptom_code.replace('_', ' ').strip().capitalize()


def get_categorized_symptoms():
    """
    Return list of category dictionaries for the checker UI:
    [
        {
            'name': 'Skin & External',
            'slug': 'skin_and_external',
            'symptoms': [{'code': 'itching', 'label': 'Itching'}, ...]
        },
        ...
    ]
    """
    categorized = []
    for cat_name, symptoms in SYMPTOM_CATEGORIES.items():
        slug = cat_name.lower().replace('&', 'and').replace(',', '').replace(' ', '_')
        items = [{'code': s, 'label': get_symptom_label(s)} for s in symptoms]
        categorized.append({
            'name': cat_name,
            'slug': slug,
            'symptoms': items,
        })
    return categorized


def predict(selected_symptoms):
    """
    Predict disease from a list of symptom strings and recommend a medical specialization.

    Parameters:
        selected_symptoms (iterable of str): The symptoms present.

    Returns:
        tuple (predicted_disease: str, recommended_specialization: str)

    Raises:
        ValueError: If selected_symptoms is empty or contains unknown symptom names.
        FileNotFoundError: If the model has not been trained yet.
    """
    if not selected_symptoms:
        raise ValueError("Symptom list cannot be empty.")

    # Convert to set for fast lookup and deduplication
    selected_set = set(selected_symptoms)

    model, ordered_symptoms = get_model_and_symptoms()
    valid_symptoms_set = set(ordered_symptoms)

    # Check for unrecognized symptoms
    unknown_symptoms = [s for s in selected_symptoms if s not in valid_symptoms_set]
    if unknown_symptoms:
        raise ValueError(f"Unknown symptom(s): {', '.join(unknown_symptoms)}")

    # Construct binary feature vector aligned with model training columns
    feature_row = {symptom: 1 if symptom in selected_set else 0 for symptom in ordered_symptoms}
    input_df = pd.DataFrame([feature_row], columns=ordered_symptoms)

    # Predict prognosis
    predicted_disease = model.predict(input_df)[0]

    # Map disease to hospital specialization
    recommended_specialization = DISEASE_SPECIALIZATION_MAP.get(predicted_disease)
    if not recommended_specialization:
        raise ValueError(f"No specialization mapped for predicted disease '{predicted_disease}'.")

    return predicted_disease, recommended_specialization
