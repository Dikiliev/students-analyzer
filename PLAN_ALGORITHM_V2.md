# План реализации: Улучшенный алгоритм прогнозирования v2

## Контекст

Django 4.2 проект `student-analyzer`. БРС-система (Балльно-Рейтинговая Система).
Рабочая директория: `p:\дипломные\student-analyzer`

Цель: заменить простое линейное прогнозирование на многофакторный скоринг с:
- Фильтрацией по **текущему семестру** (прошлые семестры — архив, не смешиваем с прогнозом)
- **Тренд аттестаций** (att2 − att1): сигнал о динамике
- **Взвешивание** предметов по `subject.hours`
- **Исторический базлайн** из прошлых семестров
- **Уровень уверенности** прогноза (0–100%)
- **Детальные рекомендации** с конкретными цифрами

---

## Важно прочитать перед реализацией

Перед началом каждой задачи агент должен прочитать актуальные файлы через Read-инструмент.
Ключевые файлы:
- `grades/models.py` — SubjectRecord, Subject, Attendance
- `predictions/models.py` — Prediction
- `predictions/calculator.py` — текущий алгоритм (заменяем полностью)
- `templates/predictions/prediction_list.html` — шаблон (обновляем)
- `predictions/views.py` — вьюхи прогнозов

---

## Задача 1: Обновление модели SubjectRecord

**Файл:** `grades/models.py`

**Проблема:** `attestation1` и `attestation2` имеют `default=0`, что не позволяет
отличить "аттестация ещё не проводилась" от "студент не сдал (0 баллов)".

**Что сделать:**

1. В классе `SubjectRecord` изменить поля `attestation1` и `attestation2`:
   - Было: `SmallIntegerField(choices=ATTESTATION_CHOICES, default=0)`
   - Стало: `SmallIntegerField(choices=ATTESTATION_CHOICES, null=True, blank=True, default=None)`

2. В `ATTESTATION_CHOICES` добавить отображение None (для admin/форм Django сам обработает, но явно указать в choices не нужно — Django отобразит пустое поле автоматически при `null=True`).

3. Обновить property `accumulated_score` — заменить прямое использование `self.attestation1` и `self.attestation2` на `(self.attestation1 or 0)` и `(self.attestation2 or 0)`:
   ```python
   @property
   def accumulated_score(self):
       total = (
           self.attendance_score
           + (self.attestation1 or 0)
           + (self.attestation2 or 0)
           + self.current_grade_score
           + self.bonus_points
       )
       return min(total, 70)
   ```

4. После изменения модели создать и применить миграцию:
   ```
   python manage.py makemigrations grades --name="attestation_nullable"
   python manage.py migrate
   ```

**Проверка:** убедиться что `python manage.py check` не выдаёт ошибок.

---

## Задача 2: Обновление модели Prediction

**Файл:** `predictions/models.py`

**Что добавить** — три новых поля в класс `Prediction` (после `predicted_score`):

```python
# Уверенность прогноза (0–100): насколько заполнены данные текущего семестра
confidence_score = models.DecimalField(
    max_digits=5, decimal_places=1, default=0,
    verbose_name='Уверенность прогноза %'
)
# Средний итоговый балл за прошлые семестры (None если истории нет)
historical_baseline = models.DecimalField(
    max_digits=5, decimal_places=2, null=True, blank=True,
    verbose_name='Исторический базлайн'
)
# Отклонение текущего прогноза от базлайна (None если истории нет)
baseline_deviation = models.DecimalField(
    max_digits=5, decimal_places=2, null=True, blank=True,
    verbose_name='Отклонение от базлайна'
)
```

Также добавить в `__str__` и `risk_badge` — без изменений (они уже есть).

После изменения создать и применить миграцию:
```
python manage.py makemigrations predictions --name="prediction_confidence_baseline"
python manage.py migrate
```

---

## Задача 3: Полная замена calculator.py

**Файл:** `predictions/calculator.py`

Заменить полностью. Вот точный код нового алгоритма:

```python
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
    c += 0.20 if att_total > 0 else 0           # есть посещаемость
    c += 0.30 if record.attestation1 is not None else 0   # аттестация 1 проводилась
    c += 0.30 if record.attestation2 is not None else 0   # аттестация 2 проводилась
    c += 0.20 if record.current_grade is not None else 0  # оценка текущего контроля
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
        max_possible = 20
        could_get = max_possible - lost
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
                # Если есть хоть одна серьёзная проблема → минимум medium
                if risk == Prediction.RISK_LOW:
                    risk = Prediction.RISK_MEDIUM
            if issue['type'] == 'no_admission':
                # Недопуск — критично, поднимаем до high если много предметов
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
    from predictions.models import Prediction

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
            # Не дублируем если уже выдали рекомендацию по недопуску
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

    weighted_composite = sum(
        a['composite_score'] * a['hours'] for a in subject_analyses
    ) / total_hours

    predicted_score = round(weighted_final, 2)

    # Уровень уверенности прогноза
    avg_confidence = sum(a['confidence'] for a in subject_analyses) / len(subject_analyses)
    confidence_score = round(avg_confidence * 100, 1)

    # Исторический базлайн
    baseline = _calculate_historical_baseline(student, current_semester)
    deviation = round(predicted_score - baseline, 2) if baseline is not None else None

    # Общая посещаемость (для display)
    from grades.models import Attendance as Att
    all_att = Att.objects.filter(student=student)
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
```

---

## Задача 4: Обновление шаблона prediction_list.html

**Файл:** `templates/predictions/prediction_list.html`

**Что изменить:**

1. В таблице добавить новую колонку **"Уверенность"** после колонки "Прогноз":
   ```html
   <th>Уверенность</th>
   ```
   И в теле таблицы:
   ```html
   <td>
     <span style="color:{% if p.confidence_score >= 70 %}var(--success)
                         {% elif p.confidence_score >= 40 %}var(--warning)
                         {% else %}var(--danger){% endif %}">
       {{ p.confidence_score|floatformat:0 }}%
     </span>
   </td>
   ```

2. Добавить блок **"Исторический базлайн"** — в строку таблицы или во всплывающий блок.
   Если `p.historical_baseline` не None:
   ```html
   <td class="text-sm text-muted">
     {% if p.historical_baseline %}
       {{ p.historical_baseline|floatformat:0 }}б
       {% if p.baseline_deviation %}
         <span style="color:{% if p.baseline_deviation >= 0 %}var(--success){% else %}var(--danger){% endif %}">
           ({{ p.baseline_deviation|floatformat:1 }})
         </span>
       {% endif %}
     {% else %}—{% endif %}
   </td>
   ```
   Добавить `<th>Базлайн</th>` в заголовок.

3. Обновить блок **"Как рассчитывается балл"** — добавить описание новых факторов прогноза:
   ```html
   <strong>Прогноз v2 учитывает:</strong><br>
   &nbsp; Тренд аттестаций (att2 − att1) &nbsp;|&nbsp;
   Взвешивание по часам предмета &nbsp;|&nbsp;
   Исторический базлайн &nbsp;|&nbsp;
   Уверенность по заполненности данных
   ```

4. В заголовках таблицы добавить `colspan` поправку (было 7 колонок, станет 9):
   ```html
   <thead>
     <tr>
       <th>Студент</th><th>Группа</th><th>Накоп. ср.</th>
       <th>Посещ.</th><th>Прогноз</th><th>Уверенн.</th>
       <th>Базлайн</th><th>Оценка</th><th>Риск</th>
     </tr>
   </thead>
   ```
   И в `{% empty %}` изменить `colspan="7"` на `colspan="9"`.

---

## Задача 5: Обновление forms.py (если нужно)

**Файл:** `grades/forms.py`

Прочитать файл. Если в `SubjectRecordForm` поля `attestation1` / `attestation2`
указаны явно (не через `fields = '__all__'`), убедиться что они позволяют пустое значение.
Обычно Django сам обработает `null=True, blank=True` правильно в ModelForm.

Если форма использует `widgets` для этих полей — проверить что `required=False` установлен.

---

## Задача 6: Финальная проверка

После всех изменений:

1. Запустить проверку:
   ```
   python manage.py check
   ```

2. Убедиться что миграции применены:
   ```
   python manage.py showmigrations
   ```

3. Запустить пересчёт прогнозов вручную через shell:
   ```python
   python manage.py shell
   >>> from predictions.calculator import recalculate_all
   >>> recalculate_all()
   ```

4. Проверить что в базе появились значения `confidence_score`, и что старые прогнозы обновились корректно.

---

---

# Математическое описание алгоритма (для ВКР)

## 1. Постановка задачи

Задача прогнозирования итоговой успеваемости студента решается в условиях неполных данных:
в течение семестра данные накапливаются постепенно — часть аттестаций ещё не проведена,
экзамены не сданы. Требуется алгоритм, который:

- корректно работает на любом этапе семестра (от первой недели до сессии);
- учитывает несколько независимых факторов, а не только итоговый балл;
- разделяет данные текущего и прошлых семестров;
- выдаёт не только прогноз, но и причины риска и конкретные рекомендации.

---

## 2. Входные данные

Для студента s, обучающегося в текущем семестре τ, имеется набор предметов
**I = {1, 2, ..., N}**. Для каждого предмета i определены:

| Обозначение | Смысл | Диапазон |
|-------------|-------|----------|
| `a_att,i` | Балл за посещаемость | 0–20 |
| `A1_i` | Аттестация 1 | {None, 0, 6, 8, 10} |
| `A2_i` | Аттестация 2 | {None, 0, 6, 8, 10} |
| `g_i` | Балл текущего контроля | {None, 0, 19, 22, 25} |
| `b_i` | Бонусные баллы | 0–5 |
| `h_i` | Трудоёмкость (часов) | >0 |
| `e_i` | Балл за экзамен (если сдан) | {None, 0–30} |

`None` означает "данные ещё не внесены" (аттестация не проводилась, оценка не выставлена).

Накопленный балл по предмету:

```
acc_i = a_att,i + (A1_i ?? 0) + (A2_i ?? 0) + g_i + b_i,  max 70
```

где `??` — оператор "значение или ноль при None".

---

## 3. Шаг 1: Нормализованные факторы

Каждый компонент нормируется в диапазон [0, 1]:

```
f_att,i    = a_att,i / 20

f_attest,i = ((A1_i ?? 0) + (A2_i ?? 0)) / 20

f_grade,i  = g_i / 25       (g_i ?? 0)

f_trend,i  = ( (A2_i - A1_i) / 10 + 1 ) / 2    если оба != None
           = 0.5                                   иначе (нейтральный)
```

---

## 4. Шаг 2: Составной показатель качества по предмету

Взвешенная сумма нормализованных факторов:

```
Q_i = w_att · f_att,i + w_attest · f_attest,i + w_grade · f_grade,i + w_trend · f_trend,i
```

Значения весов:

| Фактор | Вес |
|--------|-----|
| Посещаемость | w_att = 0.25 |
| Аттестации | w_attest = 0.30 |
| Текущий контроль | w_grade = 0.25 |
| Тренд аттестаций | w_trend = 0.20 |

Штраф за отсутствие допуска (если acc_i < 40):

```
penalty_i = min(0.30,  (40 - acc_i) / 40)
Q_i = max(0, Q_i - penalty_i)
```

Таким образом `Q_i ∈ [0, 1]`, где 0 — критическое состояние, 1 — идеальное.

---

## 5. Шаг 3: Прогноз балла за экзамен

Для предметов с формой контроля "экзамен" (если экзамен ещё не сдан):

**Базовое предсказание** (линейное масштабирование накопленного балла):
```
base_exam_i = (acc_i / 70) × 25
```

**Поправки** (корректируют базовое предсказание):

```
δ_trend,i = trend_i × 3,  где trend_i = (A2_i - A1_i) / 10  ∈ [-1, +1]
            = 0                          если аттестации не проводились

δ_grade,i = +2 если g_i = 5
            +1 если g_i = 4
             0 если g_i = 3 или None
            -2 если g_i = 2

δ_att,i   = +2 если att%_i ≥ 90%
            +1 если att%_i ≥ 80%
             0 если att%_i ≥ 70%
            -2 если att%_i < 70%
             0 если данных о посещаемости нет
```

Итоговый прогноз:
```
exam_hat_i = clamp(base_exam_i + δ_trend,i + δ_grade,i + δ_att,i,  0, 30)
```

---

## 6. Шаг 4: Прогнозируемый итоговый балл по предмету

```
F_i = min(acc_i + exam_hat_i, 100)    — экзамен, результат не известен
F_i = min(acc_i + e_i, 100)           — экзамен, результат известен
F_i = acc_i                            — зачёт (автомат если acc_i ≥ 51)
```

---

## 7. Шаг 5: Взвешенная агрегация по предметам

Вес каждого предмета пропорционален его трудоёмкости:

```
W_i = h_i / Σ_{j=1}^{N} h_j
```

Прогнозируемый итоговый балл студента:
```
F_pred = Σ_{i=1}^{N} W_i · F_i
```

Составной показатель качества:
```
Q_total = Σ_{i=1}^{N} W_i · Q_i
```

---

## 8. Шаг 6: Уровень уверенности прогноза

Уверенность отражает, насколько данные заполнены:

Для каждого предмета i:
```
C_i = 0.20 · [att_total_i > 0]      — есть данные о посещаемости
    + 0.30 · [A1_i ≠ None]           — аттестация 1 проводилась
    + 0.30 · [A2_i ≠ None]           — аттестация 2 проводилась
    + 0.20 · [g_i ≠ None]            — оценка текущего контроля выставлена

C_i ∈ [0, 1]
```

Общий уровень уверенности (в процентах):
```
Confidence = ( (1/N) · Σ_{i=1}^{N} C_i ) × 100%
```

**Интерпретация:**
- Confidence ≥ 70% — прогноз достоверен
- 40% ≤ Confidence < 70% — прогноз приблизительный, данных недостаточно
- Confidence < 40% — начало семестра, прогноз ориентировочный

---

## 9. Шаг 7: Исторический базлайн

Если студент обучается не первый семестр, вычисляется ожидаемый уровень:

```
Baseline = (1/M) · Σ_{j ∈ Прошлые семестры} F_j

Deviation = F_pred - Baseline
```

где M — количество записей в прошлых семестрах.

**Интерпретация отклонения:**
- Deviation < −15 — студент значительно хуже своего обычного уровня → дополнительный сигнал тревоги
- −15 ≤ Deviation ≤ +10 — в пределах нормальных колебаний
- Deviation > +10 — студент идёт лучше обычного

---

## 10. Шаг 8: Определение уровня риска

**Базовый уровень** по F_pred:

| F_pred | Уровень риска |
|--------|--------------|
| ≥ 76 | Низкий |
| 51–75 | Средний |
| < 51 | Высокий |

**Жёсткие правила повышения риска** (override):
1. `∃i: acc_i < 40` — есть хотя бы один предмет без допуска → минимум **Средний**
2. `∃i: F_i < 51` — хотя бы один предмет под угрозой двойки → минимум **Средний**
3. `∃i: att%_i < 60%` — критическая посещаемость → минимум **Средний**
4. `|{i: acc_i < 40}| ≥ 2` — два и более предмета без допуска → **Высокий**

---

## 11. Шаг 9: Рекомендации

Рекомендации генерируются детерминированно из собранных проблем по каждому предмету.
Каждая рекомендация содержит:
- Название предмета
- Конкретную проблему с числами (например: "не хватает 8 баллов до допуска")
- Конкретное действие

**Категории рекомендаций:**

| Проблема | Шаблон рекомендации |
|----------|---------------------|
| acc_i < 40 | "{Предмет}: не хватает {40-acc} балл(ов) до допуска — сдайте задолженности" |
| att%_i < 75% | "{Предмет}: посещаемость {att%}% — теряете баллы (сейчас {att_score}/20)" |
| F_i < 51 | "{Предмет}: прогноз {F_i}б — нужно улучшить результат до экзамена" |
| A2_i < A1_i | "{Предмет}: результат аттестации снизился ({A1}→{A2}) — обратитесь к преподавателю" |
| Deviation < -15 | "Текущий прогноз на {|Deviation|}б ниже вашего обычного уровня ({Baseline}б)" |

---

## 12. Сравнение версий алгоритма

| Критерий | v1 (старый) | v2 (новый) |
|----------|-------------|------------|
| Прогноз экзамена | Линейный от накопленного | + тренд аттестаций + качество оценки + посещаемость |
| Агрегация по предметам | Простое среднее | Взвешенное по часам предмета |
| Определение риска | Только по итоговому баллу | Многофакторный + жёсткие overrides |
| Данные для прогноза | Все семестры смешаны | Только текущий семестр |
| Посещаемость | Только общая | По каждому предмету отдельно |
| Уверенность прогноза | Нет | Вычисляется явно (0–100%) |
| Исторический контекст | Нет | Базлайн из прошлых семестров |
| Рекомендации | Общие фразы | С конкретными числами и предметами |
| Аттестация "не проводилась" | Трактуется как 0 | Обрабатывается отдельно (None) |
