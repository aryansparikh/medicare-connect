from django.contrib import admin
from .models import SymptomRecord


@admin.register(SymptomRecord)
class SymptomRecordAdmin(admin.ModelAdmin):
    list_display = ('patient', 'predicted_disease', 'recommended_specialty', 'created_at')
    list_filter = ('predicted_disease', 'recommended_specialty', 'created_at')
    search_fields = ('patient__user__username', 'patient__user__first_name', 'patient__user__last_name', 'predicted_disease')
    readonly_fields = ('patient', 'symptoms', 'predicted_disease', 'recommended_specialty', 'created_at')
