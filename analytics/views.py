from django.shortcuts import render
from django.contrib.auth.decorators import login_required
from grades.models import Subject, SubjectRecord, Attendance
from students.models import Group


@login_required
def analytics_index(request):
    # Средний накопленный балл по группам
    groups = []
    for g in Group.objects.select_related('faculty').all():
        recs = list(SubjectRecord.objects.filter(student__group=g))
        sc = [r.accumulated_score for r in recs] if recs else []
        g.avg = round(sum(sc)/len(sc), 1) if sc else None
        g.student_count = g.students.filter(is_active=True).count()
        g.record_count = len(recs)
        groups.append(g)

    # По предметам
    subjects = list(Subject.objects.all())
    for s in subjects:
        recs = list(s.subject_records.all())
        s.avg = round(sum(r.final_score for r in recs)/len(recs), 1) if recs else None
        s.records_count = len(recs)

    # Распределение оценок 2–5
    all_recs = list(SubjectRecord.objects.all())
    grade_dist = {2: 0, 3: 0, 4: 0, 5: 0}
    for r in all_recs:
        grade_dist[r.grade_5] = grade_dist.get(r.grade_5, 0) + 1

    # Динамика по семестрам
    sem_map = {}
    for r in all_recs:
        sem_map.setdefault(r.semester, []).append(r.accumulated_score)
    sem_labels = sorted(sem_map)
    sem_values = [round(sum(sem_map[s])/len(sem_map[s]), 1) for s in sem_labels]

    # Посещаемость по группам
    att_labels = []
    att_values = []
    for g in groups:
        recs_a = Attendance.objects.filter(student__group=g)
        t = recs_a.count()
        if t > 0:
            att_labels.append(g.name)
            att_values.append(round(recs_a.filter(present=True).count() / t * 100, 1))

    context = {
        'groups': groups,
        'subjects': subjects,
        'grade_dist_labels': [f'Оценка {k}' for k in sorted(grade_dist)],
        'grade_dist_values': [grade_dist[k] for k in sorted(grade_dist)],
        'sem_labels': [f'Семестр {s}' for s in sem_labels],
        'sem_values': sem_values,
        'att_labels': att_labels,
        'att_values': att_values,
        'total_recs': len(all_recs),
    }
    return render(request, 'analytics/analytics.html', context)
