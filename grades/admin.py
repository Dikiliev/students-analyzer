from django.contrib import admin
from .models import Subject, SubjectRecord, Attendance


@admin.register(Subject)
class SubjectAdmin(admin.ModelAdmin):
    list_display = ('name', 'short_name', 'subject_type', 'semester', 'hours')
    list_filter = ('subject_type', 'semester')
    search_fields = ('name',)


@admin.register(SubjectRecord)
class SubjectRecordAdmin(admin.ModelAdmin):
    list_display = (
        'student', 'subject', 'semester',
        'attestation1', 'attestation2', 'current_grade',
        'bonus_points', 'exam_score',
    )
    list_filter = ('subject__subject_type', 'semester', 'subject')
    search_fields = ('student__last_name', 'student__first_name')
    readonly_fields = ('created_at', 'updated_at')


@admin.register(Attendance)
class AttendanceAdmin(admin.ModelAdmin):
    list_display = ('student', 'subject', 'date', 'present', 'reason')
    list_filter = ('present', 'subject')
    search_fields = ('student__last_name', 'student__first_name')
    date_hierarchy = 'date'
