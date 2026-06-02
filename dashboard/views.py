from collections import defaultdict
from types import SimpleNamespace
from django.shortcuts import render
from django.contrib.auth.decorators import login_required
from students.models import Student
from grades.models import SubjectRecord, Attendance
from predictions.models import Prediction

_CG_SCORE = {2: 0, 3: 19, 4: 22, 5: 25}


def _build_att_map():
    """Один запрос: {(student_id, subject_id): [total, present]}."""
    att_map = defaultdict(lambda: [0, 0])
    for row in Attendance.objects.values('student_id', 'subject_id', 'present'):
        key = (row['student_id'], row['subject_id'])
        att_map[key][0] += 1
        if row['present']:
            att_map[key][1] += 1
    return att_map


def _fast_acc(rec, att_map):
    t, p = att_map[(rec.student_id, rec.subject_id)]
    att_score = max(0, min(20, int(p / t * 100) - 80)) if t else 0
    return min(
        att_score
        + (rec.attestation1 or 0)
        + (rec.attestation2 or 0)
        + _CG_SCORE.get(rec.current_grade, 0)
        + rec.bonus_points,
        70,
    )


def _fast_final(rec, acc):
    if rec.subject.subject_type == 'zachot':
        return acc
    return min(acc + (rec.exam_score or 0), 100)


@login_required
def index(request):
    total_students = Student.objects.filter(is_active=True).count()
    total_records = SubjectRecord.objects.count()

    # ── 2 bulk-запроса вместо ~800 ────────────────────────────────────────
    all_recs = list(
        SubjectRecord.objects
        .select_related('student__group', 'subject')
        .all()
    )
    att_map = _build_att_map()

    # Вычисляем накопленные баллы в Python без дополнительных запросов
    acc_scores = []
    group_map = defaultdict(list)
    for rec in all_recs:
        acc = _fast_acc(rec, att_map)
        acc_scores.append(acc)
        group_map[rec.student.group.name].append(acc)

    avg_score = round(sum(acc_scores) / len(acc_scores), 1) if acc_scores else 0

    preds = Prediction.objects.filter(subject=None)
    risk_low    = preds.filter(risk_level='low').count()
    risk_medium = preds.filter(risk_level='medium').count()
    risk_high   = preds.filter(risk_level='high').count()

    top_students  = (preds.filter(risk_level='low')
                     .select_related('student', 'student__group')
                     .order_by('-predicted_score')[:5])
    risk_students = (preds.filter(risk_level='high')
                     .select_related('student', 'student__group')
                     .order_by('predicted_score')[:5])

    # Последние записи — grade_5/final_score вычисляем сразу, не через property
    recent_records = []
    for rec in SubjectRecord.objects.select_related('student', 'subject').order_by('-updated_at')[:8]:
        acc = _fast_acc(rec, att_map)
        final = _fast_final(rec, acc)
        grade5 = 5 if final >= 96 else 4 if final >= 76 else 3 if final >= 51 else 2
        recent_records.append(SimpleNamespace(
            student=rec.student,
            subject=rec.subject,
            grade_5=grade5,
            final_score=final,
        ))

    # График по группам
    chart_items = sorted(group_map.items())[:10]
    chart_group_labels = [name for name, _ in chart_items]
    chart_group_values = [round(sum(vals) / len(vals), 1) for _, vals in chart_items]

    context = dict(
        total_students=total_students, total_records=total_records,
        avg_score=avg_score,
        risk_low=risk_low, risk_medium=risk_medium, risk_high=risk_high,
        top_students=top_students, risk_students=risk_students,
        recent_records=recent_records,
        chart_group_labels=chart_group_labels,
        chart_group_values=chart_group_values,
        total_predictions=preds.count(),
    )
    return render(request, 'dashboard/index.html', context)
