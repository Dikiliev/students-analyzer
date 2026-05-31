from django import forms
from .models import Subject, SubjectRecord, Attendance


class SubjectForm(forms.ModelForm):
    class Meta:
        model = Subject
        fields = ['name', 'short_name', 'subject_type', 'hours', 'semester']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control'}),
            'short_name': forms.TextInput(attrs={'class': 'form-control'}),
            'subject_type': forms.Select(attrs={'class': 'form-select'}),
            'hours': forms.NumberInput(attrs={'class': 'form-control'}),
            'semester': forms.NumberInput(attrs={'class': 'form-control'}),
        }
        labels = {
            'name': 'Название', 'short_name': 'Краткое название',
            'subject_type': 'Форма контроля', 'hours': 'Часов', 'semester': 'Семестр',
        }


class SubjectRecordForm(forms.ModelForm):
    class Meta:
        model = SubjectRecord
        fields = [
            'student', 'subject', 'semester',
            'attestation1', 'attestation2',
            'current_grade', 'bonus_points', 'exam_score',
        ]
        widgets = {
            'student': forms.Select(attrs={'class': 'form-select'}),
            'subject': forms.Select(attrs={'class': 'form-select'}),
            'semester': forms.NumberInput(attrs={'class': 'form-control', 'min': 1, 'max': 12}),
            'attestation1': forms.Select(attrs={'class': 'form-select'}),
            'attestation2': forms.Select(attrs={'class': 'form-select'}),
            'current_grade': forms.Select(attrs={'class': 'form-select'}),
            'bonus_points': forms.NumberInput(attrs={'class': 'form-control', 'min': 0, 'max': 5}),
            'exam_score': forms.NumberInput(attrs={'class': 'form-control', 'min': 0, 'max': 30}),
        }
        labels = {
            'student': 'Студент',
            'subject': 'Предмет',
            'semester': 'Семестр',
            'attestation1': 'Аттестация 1',
            'attestation2': 'Аттестация 2',
            'current_grade': 'Средний балл текущего контроля',
            'bonus_points': 'Бонусные баллы (0–5)',
            'exam_score': 'Баллы за экзамен (0–30)',
        }
        help_texts = {
            'exam_score': 'Заполняется только для экзамена. Оставьте пустым для зачёта.',
            'current_grade': 'Итоговая оценка по текущей работе (тесты, практика, КР).',
        }


class AttendanceForm(forms.ModelForm):
    class Meta:
        model = Attendance
        fields = ['student', 'subject', 'date', 'present', 'reason']
        widgets = {
            'student': forms.Select(attrs={'class': 'form-select'}),
            'subject': forms.Select(attrs={'class': 'form-select'}),
            'date': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
            'present': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'reason': forms.TextInput(attrs={'class': 'form-control'}),
        }
        labels = {
            'student': 'Студент', 'subject': 'Предмет', 'date': 'Дата',
            'present': 'Присутствовал', 'reason': 'Причина отсутствия',
        }


class RecordFilterForm(forms.Form):
    student_q = forms.CharField(
        required=False,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Поиск по студенту'}),
    )
    subject = forms.ModelChoiceField(
        queryset=Subject.objects.all(), required=False, empty_label='Все предметы',
        widget=forms.Select(attrs={'class': 'form-select'}),
    )
    semester = forms.IntegerField(
        required=False,
        widget=forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'Семестр'}),
    )
