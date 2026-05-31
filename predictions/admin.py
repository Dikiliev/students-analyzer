from django.contrib import admin
from .models import Prediction


@admin.register(Prediction)
class PredictionAdmin(admin.ModelAdmin):
    list_display = ('student', 'predicted_score', 'risk_level', 'avg_grade', 'attendance_pct', 'activity_pct', 'calculated_at')
    list_filter = ('risk_level',)
    search_fields = ('student__last_name', 'student__first_name')
    readonly_fields = ('calculated_at',)
