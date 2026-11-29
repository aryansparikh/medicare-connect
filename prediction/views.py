"""
prediction/views.py

Views for the AI-assisted disease prediction workflow (Mission 5B):
- symptom_checker_view: Searchable, categorized symptom selection for patients.
- symptom_result_view: AI prediction result with emergency alerts, disclaimer, and direct booking.
- symptom_history_view: Patient's private history of previous symptom checks.
"""

from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render

from accounts.decorators import role_required
from doctors.models import Specialization
from patients.models import Patient
from .models import SymptomRecord
from .services import (
    DISCLAIMER_MESSAGE,
    EMERGENCY_ALERT_MESSAGE,
    EMERGENCY_DISEASES,
    get_categorized_symptoms,
    predict,
)


@role_required('patient')
def symptom_checker_view(request):
    """
    Symptom checker form for patients.
    Presents the 50 model symptoms categorized by body area with instant search.
    """
    categories = get_categorized_symptoms()

    if request.method == 'POST':
        selected_symptoms = request.POST.getlist('symptoms')

        # Require at least one symptom
        if not selected_symptoms:
            messages.error(request, "Please select at least one symptom.")
            return render(
                request,
                'prediction/checker.html',
                {
                    'categories': categories,
                    'selected_symptoms': [],
                },
            )

        try:
            predicted_disease, recommended_specialty = predict(selected_symptoms)
        except ValueError as err:
            messages.error(request, str(err))
            return render(
                request,
                'prediction/checker.html',
                {
                    'categories': categories,
                    'selected_symptoms': selected_symptoms,
                },
            )

        # Ensure patient profile exists
        patient = getattr(request.user, 'patient_profile', None)
        if not patient:
            patient, _ = Patient.objects.get_or_create(user=request.user)

        # Save historical record of this prediction session
        record = SymptomRecord.objects.create(
            patient=patient,
            symptoms=selected_symptoms,
            predicted_disease=predicted_disease,
            recommended_specialty=recommended_specialty,
        )

        return redirect('prediction:result', pk=record.pk)

    # GET request
    return render(
        request,
        'prediction/checker.html',
        {
            'categories': categories,
            'selected_symptoms': [],
        },
    )


@role_required('patient')
def symptom_result_view(request, pk):
    """
    Displays the prediction result for a specific SymptomRecord.
    Enforces record ownership so a patient cannot access another patient's results.
    """
    record = get_object_or_404(SymptomRecord, pk=pk, patient__user=request.user)

    is_emergency = record.predicted_disease in EMERGENCY_DISEASES
    specialization = Specialization.objects.filter(name=record.recommended_specialty).first()

    context = {
        'record': record,
        'is_emergency': is_emergency,
        'emergency_message': EMERGENCY_ALERT_MESSAGE,
        'disclaimer': DISCLAIMER_MESSAGE,
        'specialization': specialization,
    }
    return render(request, 'prediction/result.html', context)


@role_required('patient')
def symptom_history_view(request):
    """
    Shows the patient's own history of past symptom checks.
    """
    records = SymptomRecord.objects.filter(patient__user=request.user).order_by('-created_at')
    return render(request, 'prediction/history.html', {'records': records})
