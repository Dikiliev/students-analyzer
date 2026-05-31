from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db.models import Q, Avg
from .models import Student, Group, Faculty
from .forms import StudentForm, StudentFilterForm, GroupForm, FacultyForm
from predictions.calculator import recalculate_prediction


@login_required
def student_list(request):
    qs = Student.objects.select_related('group', 'group__faculty')
    form = StudentFilterForm(request.GET)
    if form.is_valid():
        q = form.cleaned_data.get('q')
        group = form.cleaned_data.get('group')
        faculty = form.cleaned_data.get('faculty')
        is_active = form.cleaned_data.get('is_active')
        if q:
            qs = qs.filter(
                Q(last_name__icontains=q) | Q(first_name__icontains=q) |
                Q(patronymic__icontains=q) | Q(student_id__icontains=q)
            )
        if group:
            qs = qs.filter(group=group)
        if faculty:
            qs = qs.filter(group__faculty=faculty)
        if is_active == '1':
            qs = qs.filter(is_active=True)
        elif is_active == '0':
            qs = qs.filter(is_active=False)

    return render(request, 'students/student_list.html', {
        'students': qs, 'form': form, 'total': qs.count()
    })


@login_required
def student_detail(request, pk):
    student = get_object_or_404(Student, pk=pk)
    records = student.subject_records.select_related('subject').order_by('semester', 'subject__name')
    attendance = student.attendance.select_related('subject').order_by('-date')

    # График по семестрам (средний накопленный балл)
    sem_data = {}
    for r in records:
        sem = r.semester
        if sem not in sem_data:
            sem_data[sem] = []
        sem_data[sem].append(r.accumulated_score)

    chart_labels = sorted(sem_data.keys())
    chart_data = [round(sum(sem_data[s]) / len(sem_data[s]), 1) for s in chart_labels]

    prediction = student.predictions.filter(subject=None).first()
    att_pct = student.get_attendance_pct()

    # Статистика по оценкам
    grade_counts = {2: 0, 3: 0, 4: 0, 5: 0}
    for r in records:
        g = r.grade_5
        grade_counts[g] = grade_counts.get(g, 0) + 1

    context = {
        'student': student,
        'records': records,
        'attendance': attendance[:15],
        'chart_labels': [f'Семестр {s}' for s in chart_labels],
        'chart_data': chart_data,
        'prediction': prediction,
        'att_pct': att_pct,
        'grade_counts': grade_counts,
    }
    return render(request, 'students/student_detail.html', context)


@login_required
def student_create(request):
    form = StudentForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        student = form.save()
        messages.success(request, f'Студент {student.full_name} добавлен.')
        return redirect('students:detail', pk=student.pk)
    return render(request, 'students/student_form.html', {'form': form, 'title': 'Добавить студента'})


@login_required
def student_edit(request, pk):
    student = get_object_or_404(Student, pk=pk)
    form = StudentForm(request.POST or None, instance=student)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Данные обновлены.')
        return redirect('students:detail', pk=student.pk)
    return render(request, 'students/student_form.html', {
        'form': form, 'title': 'Редактировать студента', 'student': student
    })


@login_required
def student_delete(request, pk):
    student = get_object_or_404(Student, pk=pk)
    if request.method == 'POST':
        name = student.full_name
        student.delete()
        messages.success(request, f'Студент {name} удалён.')
        return redirect('students:list')
    return render(request, 'students/student_confirm_delete.html', {'student': student})


# Groups
@login_required
def group_list(request):
    groups = Group.objects.select_related('faculty').all()
    return render(request, 'students/group_list.html', {'groups': groups})


@login_required
def group_create(request):
    form = GroupForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        g = form.save()
        messages.success(request, f'Группа {g.name} создана.')
        return redirect('students:groups')
    return render(request, 'students/group_form.html', {'form': form, 'title': 'Добавить группу'})


@login_required
def group_edit(request, pk):
    group = get_object_or_404(Group, pk=pk)
    form = GroupForm(request.POST or None, instance=group)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Группа обновлена.')
        return redirect('students:groups')
    return render(request, 'students/group_form.html', {
        'form': form, 'title': 'Редактировать группу', 'group': group
    })


# Faculties
@login_required
def faculty_list(request):
    return render(request, 'students/faculty_list.html', {'faculties': Faculty.objects.all()})


@login_required
def faculty_create(request):
    form = FacultyForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        f = form.save()
        messages.success(request, f'Факультет {f.name} добавлен.')
        return redirect('students:faculties')
    return render(request, 'students/faculty_form.html', {'form': form, 'title': 'Добавить факультет'})
