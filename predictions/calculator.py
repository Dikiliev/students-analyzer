"""
Улучшенный модуль прогнозирования успеваемости v2.

Алгоритм:
  1. Определяем "текущий семестр" = max(semester) среди записей студента.
  2. Прогноз строится ТОЛЬКО по записям текущего семестра.
  3. Прошлые семестры → исторический базлайн (ожидаемый уровень студента).
  4. Многофакторный скоринг по каждому предмету:
       - посещаемость по предмету (не общая)
       - качество аттестаций
       - тренд аттестаций (att2 − att1)
       - текущая оценка
  5. Взвешенное среднее по часам предмета.
  6. Уровень уверенности: насколько заполнены данные.
  7. Детальные рекомендации с конкретными цифрами.
"""

from decimal import Decimal
from grades.models import SubjectRecord, Subject, Attendance


# ─── Веса факторов (сумма = 1.0) ──────────────────────────────────────────
WEIGHT_ATTENDANCE  = 0.25
WEIGHT_ATTESTATION = 0.30
WEIGHT_GRADE       = 0.25
WEIGHT_TREND       = 0.20


def _get_current_semester(student):
    """Текущий семестр = максимальный номер семестра среди записей студента."""
    from django.db.models import Max
    result = SubjectRecord.objects.filter(student=student).aggregate(Max('semester'))
    return result['semester__max']  # None если записей нет


def _attestation_trend(att1, att2):
    """
    Тренд аттестаций: нормализованное значение [-1, +1].
    Положительный = студент улучшился, отрицательный = ухудшился.
    Возвращает 0 (нейтральный) если хотя бы одна аттестация не проводилась.
    """
    if att1 is None or att2 is None:
        return 0.0
    return (att2 - att1) / 10.0  # att в диапазоне 0/6/8/10, разница max ±10


def _subject_attendance(student, subject):
    """Возвращает (total_count, present_count, pct) по конкретному предмету."""
    records = Attendance.objects.filter(student=student, subject=subject)
    total = records.count()
    if total == 0:
        return 0, 0, None
    present = records.filter(present=True).count()
    pct = round(present / total * 100, 1)
    return total, present, pct


def _predict_exam_score(record, att_pct):
    """
    Улучшенное предсказание балла за экзамен.
    Учитывает: накопленный балл, тренд аттестаций, качество текущей оценки,
    посещаемость по предмету.
    """
    acc = record.accumulated_score

    # Базовое предсказание (линейное масштабирование)
    base = (acc / 70) * 25

    # Поправка на тренд аттестаций: от -3 до +3 очков
    trend = _attestation_trend(record.attestation1, record.attestation2)
    adj_trend = trend * 3

    # Поправка на качество текущей оценки
    adj_grade = {5: 2, 4: 1, 3: 0, 2: -2, None: 0}.get(record.current_grade, 0)

    # Поправка на посещаемость по предмету
    if att_pct is None:
        adj_att = 0
    elif att_pct >= 90:
        adj_att = 2
    elif att_pct >= 80:
        adj_att = 1
    elif att_pct >= 70:
        adj_att = 0
    else:
        adj_att = -2

    predicted = base + adj_trend + adj_grade + adj_att
    return max(0, min(30, round(predicted)))


def _subject_composite_score(record, att_pct):
    """
    Составной показатель качества по предмету: Q ∈ [0, 1].
    Используется для общей оценки риска.
    """
    # Нормализованные факторы (0–1)
    f_att    = record.attendance_score / 20
    f_attest = ((record.attestation1 or 0) + (record.attestation2 or 0)) / 20
    f_grade  = record.current_grade_score / 25

    # Тренд: нормализуем [-1, +1] → [0, 1]
    trend = _attestation_trend(record.attestation1, record.attestation2)
    f_trend = (trend + 1) / 2

    Q = (
        WEIGHT_ATTENDANCE  * f_att    +
        WEIGHT_ATTESTATION * f_attest +
        WEIGHT_GRADE       * f_grade  +
        WEIGHT_TREND       * f_trend
    )

    # Штраф за недопуск: чем дальше от 40, тем сильнее штраф
    acc = record.accumulated_score
    if acc < 40:
        penalty = min(0.30, (40 - acc) / 40)
        Q = max(0, Q - penalty)

    return round(Q, 4)


def _subject_confidence(record, att_total):
    """
    Уверенность прогноза по предмету: C ∈ [0, 1].
    Зависит от заполненности данных.
    """
    c = 0.0
    c += 0.20 if att_total > 0 else 0
    c += 0.30 if record.attestation1 is not None else 0
    c += 0.30 if record.attestation2 is not None else 0
    c += 0.20 if record.current_grade is not None else 0
    return c


def _analyze_subject(record):
    """
    Полный анализ одного предмета. Возвращает dict с метриками и проблемами.
    """
    att_total, att_present, att_pct = _subject_attendance(record.student, record.subject)
    acc = record.accumulated_score
    subj_type = record.subject.subject_type

    # Прогнозируемый итоговый балл
    if subj_type == Subject.TYPE_ZACHOT:
        predicted_final = acc
        predicted_exam = None
    else:
        if record.exam_score is not None:
            # Экзамен уже сдан — берём факт
            predicted_exam = record.exam_score
            predicted_final = record.final_score
        else:
            predicted_exam = _predict_exam_score(record, att_pct)
            predicted_final = min(acc + predicted_exam, 100)

    trend = _attestation_trend(record.attestation1, record.attestation2)
    Q = _subject_composite_score(record, att_pct)
    C = _subject_confidence(record, att_total)

    # Сбор проблем по предмету для рекомендаций
    issues = []
    if acc < 40:
        issues.append({
            'type': 'no_admission',
            'message': f'Не хватает {40 - acc} балл(ов) до допуска',
        })
    if att_pct is not None and att_pct < 75:
        lost = record.attendance_score
        issues.append({
            'type': 'low_attendance',
            'message': f'Посещаемость {att_pct}% — теряете баллы за посещаемость '
                       f'(сейчас {lost}/20)',
        })
    if predicted_final < 51:
        issues.append({
            'type': 'fail_risk',
            'message': f'Прогноз {predicted_final} — риск неудовлетворительной оценки',
        })
    if trend < 0 and record.attestation1 is not None and record.attestation2 is not None:
        issues.append({
            'type': 'negative_trend',
            'message': f'Результат аттестации снизился '
                       f'({record.attestation1} → {record.attestation2})',
        })

    return {
        'subject_name': record.subject.short_name,
        'subject_type': subj_type,
        'hours': record.subject.hours or 72,  # fallback если часы не заданы
        'accumulated': acc,
        'predicted_final': predicted_final,
        'predicted_exam': predicted_exam,
        'att_pct': att_pct,
        'att_total': att_total,
        'trend': trend,
        'composite_score': Q,
        'confidence': C,
        'issues': issues,
        'is_admitted': record.is_admitted,
    }


def _calculate_historical_baseline(student, current_semester):
    """
    Средний итоговый балл студента по записям ПРОШЛЫХ семестров.
    Возвращает None если истории нет.
    """
    past_records = SubjectRecord.objects.filter(
        student=student
    ).exclude(semester=current_semester).select_related('subject')

    if not past_records.exists():
        return None

    finals = [r.final_score for r in past_records]
    return round(sum(finals) / len(finals), 2)


def _determine_risk(predicted_score, subject_analyses):
    """
    Определяет уровень риска с учётом жёстких правил (overrides).
    """
    from predictions.models import Prediction

    # Базовый уровень по итоговому баллу
    if predicted_score >= 76:
        risk = Prediction.RISK_LOW
    elif predicted_score >= 51:
        risk = Prediction.RISK_MEDIUM
    else:
        risk = Prediction.RISK_HIGH

    # Жёсткие правила повышения риска
    for analysis in subject_analyses:
        for issue in analysis['issues']:
            if issue['type'] in ('no_admission', 'fail_risk', 'low_attendance'):
                if risk == Prediction.RISK_LOW:
                    risk = Prediction.RISK_MEDIUM
            if issue['type'] == 'no_admission':
                no_admission_count = sum(
                    1 for a in subject_analyses
                    if any(i['type'] == 'no_admission' for i in a['issues'])
                )
                if no_admission_count >= 2:
                    risk = Prediction.RISK_HIGH

    return risk


def _generate_recommendations(subject_analyses, att_pct_overall, baseline, deviation):
    """
    Генерирует детальные рекомендации и факторы риска с конкретными цифрами.
    """
    risk_factors = []
    recommendations = []
    tips = []

    # Группируем проблемы по типу для риск-факторов
    no_admission_subjects = [
        a for a in subject_analyses
        if any(i['type'] == 'no_admission' for i in a['issues'])
    ]
    fail_risk_subjects = [
        a for a in subject_analyses
        if any(i['type'] == 'fail_risk' for i in a['issues'])
    ]
    low_att_subjects = [
        a for a in subject_analyses
        if any(i['type'] == 'low_attendance' for i in a['issues'])
    ]
    negative_trend_subjects = [
        a for a in subject_analyses
        if any(i['type'] == 'negative_trend' for i in a['issues'])
    ]

    # ── Факторы риска ────────────────────────────────────────────────────
    if no_admission_subjects:
        names = ", ".join(a['subject_name'] for a in no_admission_subjects)
        risk_factors.append(f"Нет допуска к экзамену: {names}.")

    if fail_risk_subjects:
        names = ", ".join(
            f"{a['subject_name']} ({a['predicted_final']}б)"
            for a in fail_risk_subjects
        )
        risk_factors.append(f"Риск неудовлетворительной оценки: {names}.")

    if low_att_subjects:
        parts = []
        for a in low_att_subjects:
            if a['att_pct'] is not None:
                parts.append(f"{a['subject_name']} ({a['att_pct']}%)")
        if parts:
            risk_factors.append(f"Низкая посещаемость: {', '.join(parts)}.")

    if negative_trend_subjects:
        names = ", ".join(a['subject_name'] for a in negative_trend_subjects)
        risk_factors.append(f"Снижение результатов аттестаций: {names}.")

    if baseline is not None and deviation is not None and deviation < -15:
        risk_factors.append(
            f"Текущий прогноз ({deviation:+.1f}б) значительно ниже вашего "
            f"исторического уровня ({baseline:.1f}б)."
        )

    # ── Рекомендации ─────────────────────────────────────────────────────
    for subj in no_admission_subjects:
        issue = next(i for i in subj['issues'] if i['type'] == 'no_admission')
        recommendations.append(
            f"{subj['subject_name']}: {issue['message']} — срочно сдайте "
            f"задолженности по текущему контролю."
        )

    for subj in fail_risk_subjects:
        if not any(i['type'] == 'no_admission' for i in subj['issues']):
            recommendations.append(
                f"{subj['subject_name']}: прогноз {subj['predicted_final']}б — "
                f"нужно улучшить результат до экзамена."
            )

    for subj in low_att_subjects:
        issue = next(i for i in subj['issues'] if i['type'] == 'low_attendance')
        recommendations.append(
            f"{subj['subject_name']}: {issue['message']}. Старайтесь не пропускать "
            f"оставшиеся занятия."
        )

    for subj in negative_trend_subjects:
        recommendations.append(
            f"{subj['subject_name']}: результат аттестации снизился — "
            f"обратитесь к преподавателю за консультацией."
        )

    # ── Советы ────────────────────────────────────────────────────────────
    if not risk_factors:
        tips.append("Отличный темп! Продолжайте в том же духе.")
        tips.append(
            "Вы можете получить дополнительные бонусные баллы, активно "
            "участвуя в семинарах и выступая с докладами."
        )
        if baseline is not None and deviation is not None and deviation > 10:
            tips.append(
                f"Вы идёте лучше своего обычного уровня (+{deviation:.1f}б к базлайну) — "
                f"у вас есть шанс на отличные оценки."
            )
    elif len(risk_factors) == 1:
        tips.append("Сосредоточьтесь на устранении одного проблемного предмета — "
                    "остальные в порядке.")
        tips.append("Следите за расписанием пересдач и дедлайнами.")
    else:
        tips.append("Не откладывайте долги на конец семестра — "
                    "исправить несколько предметов сразу сложнее.")
        tips.append("Составьте план: начните с предметов, которые ближе всего к допуску.")
        tips.append("Обращайтесь к преподавателям за консультациями — "
                    "большинство идут навстречу активным студентам.")

    return risk_factors, recommendations, tips


# ─── Главная функция ───────────────────────────────────────────────────────

def recalculate_prediction(student):
    """
    Пересчитывает и сохраняет улучшенный прогноз студента.
    Прогноз строится только по текущему (последнему) семестру.
    Прошлые семестры используются как исторический базлайн.
    """
    from predictions.models import Prediction

    # Текущий семестр
    current_semester = _get_current_semester(student)
    if current_semester is None:
        Prediction.objects.filter(student=student, subject=None).delete()
        return None

    # Записи текущего семестра
    current_records = list(
        SubjectRecord.objects.filter(
            student=student, semester=current_semester
        ).select_related('subject')
    )
    if not current_records:
        Prediction.objects.filter(student=student, subject=None).delete()
        return None

    # Анализ каждого предмета
    subject_analyses = [_analyze_subject(r) for r in current_records]

    # Взвешенное среднее по часам предмета
    total_hours = sum(a['hours'] for a in subject_analyses)
    if total_hours == 0:
        total_hours = len(subject_analyses)  # fallback: равный вес

    weighted_final = sum(
        a['predicted_final'] * a['hours'] for a in subject_analyses
    ) / total_hours

    predicted_score = round(weighted_final, 2)

    # Уровень уверенности прогноза
    avg_confidence = sum(a['confidence'] for a in subject_analyses) / len(subject_analyses)
    confidence_score = round(avg_confidence * 100, 1)

    # Исторический базлайн
    baseline = _calculate_historical_baseline(student, current_semester)
    deviation = round(predicted_score - baseline, 2) if baseline is not None else None

    # Общая посещаемость (для display)
    all_att = Attendance.objects.filter(student=student)
    total_att = all_att.count()
    att_pct_overall = (
        Decimal(str(round(all_att.filter(present=True).count() / total_att * 100, 1)))
        if total_att > 0 else Decimal('0')
    )

    # Уровень риска
    risk = _determine_risk(predicted_score, subject_analyses)

    # Рекомендации
    risk_factors, recommendations, tips = _generate_recommendations(
        subject_analyses, att_pct_overall, baseline, deviation
    )

    # Средний накопленный балл (для поля avg_grade)
    avg_acc = sum(
        r.accumulated_score for r in current_records
    ) / len(current_records)

    prediction, _ = Prediction.objects.update_or_create(
        student=student,
        subject=None,
        defaults={
            'avg_grade':           Decimal(str(round(avg_acc, 2))),
            'attendance_pct':      att_pct_overall,
            'activity_pct':        Decimal(str(predicted_score)),
            'predicted_score':     Decimal(str(predicted_score)),
            'risk_level':          risk,
            'risk_factors':        risk_factors,
            'recommendations':     recommendations,
            'tips':                tips,
            'confidence_score':    Decimal(str(confidence_score)),
            'historical_baseline': Decimal(str(baseline)) if baseline is not None else None,
            'baseline_deviation':  Decimal(str(deviation)) if deviation is not None else None,
        }
    )
    return prediction


def recalculate_all():
    from students.models import Student
    count = 0
    for student in Student.objects.filter(is_active=True):
        if SubjectRecord.objects.filter(student=student).exists():
            recalculate_prediction(student)
            count += 1
    return count
