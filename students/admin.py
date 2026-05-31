from django.contrib import admin
from .models import Faculty, Group, Student


@admin.register(Faculty)
class FacultyAdmin(admin.ModelAdmin):
    list_display = ('name', 'short_name')
    search_fields = ('name', 'short_name')


@admin.register(Group)
class GroupAdmin(admin.ModelAdmin):
    list_display = ('name', 'faculty', 'course', 'year_start', 'student_count')
    list_filter = ('faculty', 'course')
    search_fields = ('name',)


@admin.register(Student)
class StudentAdmin(admin.ModelAdmin):
    list_display = ('full_name', 'student_id', 'group', 'gender', 'enrollment_year', 'is_active')
    list_filter = ('group__faculty', 'group', 'gender', 'is_active', 'enrollment_year')
    search_fields = ('last_name', 'first_name', 'student_id', 'email')
    readonly_fields = ('created_at',)
