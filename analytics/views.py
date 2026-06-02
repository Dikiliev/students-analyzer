from collections import defaultdict
from django.shortcuts import render
from django.contrib.auth.decorators import login_required
from django.db.models import Count, Q
from grades.models import SubjectRecord, Attendance
from students.models import Group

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


def _calc_acc(rec, att_map):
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


def _calc_final(rec, acc):
    if rec.subject.subject_type == 'zachot':
        return acc
    return min(acc + (rec.exam_score or 0), 100)


@login_required
def analytics_index(request):
    # ── 2 bulk-запроса вместо ~800 ────────────────────────────────────────
    all_recs = list(
        SubjectRecord.objects
        .select_related('student__group__faculty', 'subject')
        .all()
    )
    att_map = _build_att_map()

    # Вычисляем все баллы в Python без дополнительных запросов
    for rec in all_recs:
        acc = _calc_acc(rec, att_map)
        rec._acc = acc
        final = _calc_final(rec, acc)
        rec._final = final
        rec._grade5 = (5 if final >= 96 else 4 if final >= 76 else 3 if final >= 51 else 2)

    # ── Агрегация по группам ──────────────────────────────────────────────
    group_buckets = defaultdict(lambda: {'obj': None, 'accs': []})
    for rec in all_recs:
        b = group_buckets[rec.student.group_id]
        b['obj'] = rec.student.group
        b['accs'].append(rec._acc)

    sc_map = {
        row['pk']: row['cnt']
        for row in Group.objects
            .annotate(cnt=Count('students', filter=Q(students__is_active=True)))
            .values('pk', 'cnt')
    }

    groups = []
    for b in sorted(group_buckets.values(), key=lambda x: x['obj'].name):
        g = b['obj']
        accs = b['accs']
        g.avg = round(sum(accs) / len(accs), 1)
        g.record_count = len(accs)
        g.student_count = sc_map.get(g.pk, 0)
        groups.append(g)

    # ── Агрегация по предметам ────────────────────────────────────────────
    subj_buckets = defaultdict(lambda: {'obj': None, 'finals': []})
    for rec in all_recs:
        b = subj_buckets[rec.subject_id]
        b['obj'] = rec.subject
        b['finals'].append(rec._final)

    subjects = []
    for b in subj_buckets.values():
        s = b['obj']
        finals = b['finals']
        s.avg = round(sum(finals) / len(finals), 1)
        s.records_count = len(finals)
        subjects.append(s)

    # ── Распределение оценок ──────────────────────────────────────────────
    grade_dist = {2: 0, 3: 0, 4: 0, 5: 0}
    for rec in all_recs:
        grade_dist[rec._grade5] += 1

    # ── Динамика по семестрам ─────────────────────────────────────────────
    sem_map = defaultdict(list)
    for rec in all_recs:
        sem_map[rec.semester].append(rec._acc)
    sem_sorted = sorted(sem_map)
    sem_values = [round(sum(sem_map[s]) / len(sem_map[s]), 1) for s in sem_sorted]

    # ── Посещаемость по группам (1 агрегатный запрос) ─────────────────────
    att_rows = (
        Attendance.objects
        .values('student__group__name')
        .annotate(
            total=Count('id'),
            present_cnt=Count('id', filter=Q(present=True)),
        )
        .order_by('student__group__name')
    )
    att_labels, att_values = [], []
    for row in att_rows:
        if row['total']:
            att_labels.append(row['student__group__name'])
            att_values.append(round(row['present_cnt'] / row['total'] * 100, 1))

    context = {
        'groups': groups,
        'subjects': subjects,
        'grade_dist_labels': [f'Оценка {k}' for k in sorted(grade_dist)],
        'grade_dist_values': [grade_dist[k] for k in sorted(grade_dist)],
        'sem_labels': [f'Семестр {s}' for s in sem_sorted],
        'sem_values': sem_values,
        'att_labels': att_labels,
        'att_values': att_values,
        'total_recs': len(all_recs),
    }
    return render(request, 'analytics/analytics.html', context)
