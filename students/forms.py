from django import forms
from .models import Student, Faculty, Group


class FacultyForm(forms.ModelForm):
    class Meta:
        model = Faculty
        fields = ['name', 'short_name', 'description']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control'}),
            'short_name': forms.TextInput(attrs={'class': 'form-control'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
        }
        labels = {'name': 'Название', 'short_name': 'Аббревиатура', 'description': 'Описание'}


class GroupForm(forms.ModelForm):
    class Meta:
        model = Group
        fields = ['name', 'faculty', 'year_start', 'course']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control'}),
            'faculty': forms.Select(attrs={'class': 'form-select'}),
            'year_start': forms.NumberInput(attrs={'class': 'form-control'}),
            'course': forms.NumberInput(attrs={'class': 'form-control'}),
        }
        labels = {'name': 'Название группы', 'faculty': 'Факультет', 'year_start': 'Год поступления', 'course': 'Курс'}


class StudentForm(forms.ModelForm):
    class Meta:
        model = Student
        fields = [
            'last_name', 'first_name', 'patronymic', 'group',
            'gender', 'birth_date', 'enrollment_year', 'student_id',
            'email', 'phone', 'is_active'
        ]
        widgets = {
            'last_name': forms.TextInput(attrs={'class': 'form-control'}),
            'first_name': forms.TextInput(attrs={'class': 'form-control'}),
            'patronymic': forms.TextInput(attrs={'class': 'form-control'}),
            'group': forms.Select(attrs={'class': 'form-select'}),
            'gender': forms.Select(attrs={'class': 'form-select'}),
            'birth_date': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
            'enrollment_year': forms.NumberInput(attrs={'class': 'form-control'}),
            'student_id': forms.TextInput(attrs={'class': 'form-control'}),
            'email': forms.EmailInput(attrs={'class': 'form-control'}),
            'phone': forms.TextInput(attrs={'class': 'form-control'}),
            'is_active': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }
        labels = {
            'last_name': 'Фамилия',
            'first_name': 'Имя',
            'patronymic': 'Отчество',
            'group': 'Группа',
            'gender': 'Пол',
            'birth_date': 'Дата рождения',
            'enrollment_year': 'Год поступления',
            'student_id': 'Студенческий билет',
            'email': 'Email',
            'phone': 'Телефон',
            'is_active': 'Активен',
        }


class StudentFilterForm(forms.Form):
    q = forms.CharField(required=False, widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Поиск по ФИО или номеру билета'}))
    group = forms.ModelChoiceField(queryset=Group.objects.all(), required=False, empty_label='Все группы', widget=forms.Select(attrs={'class': 'form-select'}))
    faculty = forms.ModelChoiceField(queryset=Faculty.objects.all(), required=False, empty_label='Все факультеты', widget=forms.Select(attrs={'class': 'form-select'}))
    is_active = forms.ChoiceField(
        choices=[('', 'Все'), ('1', 'Активные'), ('0', 'Неактивные')],
        required=False,
        widget=forms.Select(attrs={'class': 'form-select'}),
    )
