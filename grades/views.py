from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db.models import Q, Avg, Count
from .models import Subject, SubjectRecord, Attendance
from .forms import SubjectForm, SubjectRecordForm, AttendanceForm, RecordFilterForm
from predictions.calculator import recalculate_prediction


# ── Оценочные листы ──────────────────────────────────────────────────────
@login_required
def record_list(request):
    qs = SubjectRecord.objects.select_related('student', 'subject').order_by('-updated_at')
    form = RecordFilterForm(request.GET)

    if form.is_valid():
        q = form.cleaned_data.get('student_q')
        subject = form.cleaned_data.get('subject')
        semester = form.cleaned_data.get('semester')
        if q:
            qs = qs.filter(
                Q(student__last_name__icontains=q) | Q(student__first_name__icontains=q)
            )
        if subject:
            qs = qs.filter(subject=subject)
        if semester:
            qs = qs.filter(semester=semester)

    return render(request, 'grades/record_list.html', {'records': qs[:100], 'form': form})


@login_required
def record_create(request):
    form = SubjectRecordForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        record = form.save()
        recalculate_prediction(record.student)
        messages.success(request, 'Оценочный лист добавлен. Прогноз обновлён.')
        return redirect('grades:list')
    return render(request, 'grades/record_form.html', {'form': form, 'title': 'Добавить оценочный лист'})


@login_required
def record_edit(request, pk):
    record = get_object_or_404(SubjectRecord, pk=pk)
    form = SubjectRecordForm(request.POST or None, instance=record)
    if request.method == 'POST' and form.is_valid():
        form.save()
        recalculate_prediction(record.student)
        messages.success(request, 'Данные обновлены. Прогноз пересчитан.')
        return redirect('grades:list')
    return render(request, 'grades/record_form.html', {
        'form': form, 'title': 'Редактировать оценочный лист', 'record': record
    })


@login_required
def record_delete(request, pk):
    record = get_object_or_404(SubjectRecord, pk=pk)
    if request.method == 'POST':
        student = record.student
        record.delete()
        recalculate_prediction(student)
        messages.success(request, 'Запись удалена.')
        return redirect('grades:list')
    return render(request, 'grades/record_confirm_delete.html', {'record': record})


# ── Посещаемость ──────────────────────────────────────────────────────────
@login_required
def attendance_list(request):
    qs = Attendance.objects.select_related('student', 'subject').order_by('-date')
    q = request.GET.get('student', '')
    if q:
        qs = qs.filter(Q(student__last_name__icontains=q) | Q(student__first_name__icontains=q))
    return render(request, 'grades/attendance_list.html', {'records': qs[:100], 'student_q': q})


@login_required
def attendance_create(request):
    form = AttendanceForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        att = form.save()
        recalculate_prediction(att.student)
        messages.success(request, 'Запись добавлена.')
        return redirect('grades:attendance')
    return render(request, 'grades/attendance_form.html', {'form': form, 'title': 'Добавить запись посещаемости'})


@login_required
def attendance_edit(request, pk):
    att = get_object_or_404(Attendance, pk=pk)
    form = AttendanceForm(request.POST or None, instance=att)
    if request.method == 'POST' and form.is_valid():
        form.save()
        recalculate_prediction(att.student)
        messages.success(request, 'Запись обновлена.')
        return redirect('grades:attendance')
    return render(request, 'grades/attendance_form.html', {'form': form, 'title': 'Редактировать запись'})


@login_required
def attendance_delete(request, pk):
    att = get_object_or_404(Attendance, pk=pk)
    if request.method == 'POST':
        student = att.student
        att.delete()
        recalculate_prediction(student)
        messages.success(request, 'Запись удалена.')
        return redirect('grades:attendance')
    return render(request, 'grades/attendance_confirm_delete.html', {'att': att})


# ── Предметы ──────────────────────────────────────────────────────────────
@login_required
def subject_list(request):
    subjects = Subject.objects.annotate(records_count=Count('subject_records'))
    return render(request, 'grades/subject_list.html', {'subjects': subjects})


@login_required
def subject_create(request):
    form = SubjectForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        s = form.save()
        messages.success(request, f'Предмет «{s.name}» добавлен.')
        return redirect('grades:subjects')
    return render(request, 'grades/subject_form.html', {'form': form, 'title': 'Добавить предмет'})


@login_required
def subject_edit(request, pk):
    subject = get_object_or_404(Subject, pk=pk)
    form = SubjectForm(request.POST or None, instance=subject)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Предмет обновлён.')
        return redirect('grades:subjects')
    return render(request, 'grades/subject_form.html', {
        'form': form, 'title': 'Редактировать предмет', 'subject': subject
    })
