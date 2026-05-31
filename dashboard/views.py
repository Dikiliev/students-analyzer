from django.shortcuts import render
from django.contrib.auth.decorators import login_required
from django.db.models import Avg, Count
from students.models import Student, Group
from grades.models import SubjectRecord
from predictions.models import Prediction


@login_required
def index(request):
    total_students = Student.objects.filter(is_active=True).count()
    total_records = SubjectRecord.objects.count()

    # Средний накопленный балл (считаем через Python, т.к. это @property)
    records = list(SubjectRecord.objects.all())
    if records:
        avg_score = sum(r.accumulated_score for r in records) / len(records)
    else:
        avg_score = 0

    preds = Prediction.objects.filter(subject=None)
    risk_low    = preds.filter(risk_level='low').count()
    risk_medium = preds.filter(risk_level='medium').count()
    risk_high   = preds.filter(risk_level='high').count()

    top_students  = preds.filter(risk_level='low').select_related('student','student__group').order_by('-predicted_score')[:5]
    risk_students = preds.filter(risk_level='high').select_related('student','student__group').order_by('predicted_score')[:5]
    recent_records = SubjectRecord.objects.select_related('student','subject').order_by('-updated_at')[:8]

    # График по группам — средний накопленный балл
    group_data = {}
    for r in SubjectRecord.objects.select_related('student__group'):
        gname = r.student.group.name
        if gname not in group_data:
            group_data[gname] = []
        group_data[gname].append(r.accumulated_score)

    chart_group_labels = list(group_data.keys())[:10]
    chart_group_values = [round(sum(v)/len(v), 1) for v in list(group_data.values())[:10]]

    context = dict(
        total_students=total_students, total_records=total_records,
        avg_score=round(avg_score, 1),
        risk_low=risk_low, risk_medium=risk_medium, risk_high=risk_high,
        top_students=top_students, risk_students=risk_students,
        recent_records=recent_records,
        chart_group_labels=chart_group_labels,
        chart_group_values=chart_group_values,
        total_predictions=preds.count(),
    )
    return render(request, 'dashboard/index.html', context)
