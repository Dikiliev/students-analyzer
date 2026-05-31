# Student Analyzer — CLAUDE.md

## Что за проект

Django 4.2 веб-приложение для анализа успеваемости студентов на основе **БРС (Балльно-Рейтинговая Система)**. Хранит данные об аттестациях, посещаемости, текущих оценках и автоматически строит прогноз итогового балла с уровнем риска и рекомендациями.

Язык: **Python/Django**, БД: **SQLite**, фронт: **Bootstrap 5 + Chart.js**.

---

## Структура приложений

| Приложение | Назначение |
|------------|-----------|
| `accounts/` | Авторизация. CustomUser с ролями: admin / teacher / student |
| `students/` | Faculty → Group → Student |
| `grades/` | Subject, SubjectRecord (БРС-лист), Attendance |
| `predictions/` | Модель Prediction + алгоритм calculator.py |
| `analytics/` | Агрегированная статистика и графики |
| `dashboard/` | Главная страница с KPI |

---

## Ключевые модели

### SubjectRecord — сердце системы

Один лист на связку (student, subject, semester). Компоненты накопительного балла:

| Компонент | Диапазон | Формула |
|-----------|----------|---------|
| attendance_score | 0–20 | `int(attendance%) - 80`, min 0 |
| attestation1 | 0/6/8/10 | ввод вручную |
| attestation2 | 0/6/8/10 | ввод вручную |
| current_grade_score | 0/19/22/25 | оценка 2→0, 3→19, 4→22, 5→25 |
| bonus_points | 0–5 | ввод вручную |
| **accumulated_score** | **0–70** | сумма выше, max 70 |
| exam_score | 0–30 | только для экзаменов |
| **final_score** | **0–100** | accumulated + exam (max 100) |

Бизнес-правила:
- `is_admitted`: accumulated ≥ 40
- `is_auto_pass`: зачёт + accumulated ≥ 51
- grade_5: ≥96→5, ≥76→4, ≥51→3, <51→2

### Subject

- `subject_type`: `'exam'` или `'zachot'`
- `hours`: кол-во часов (используется для взвешивания)
- `semester`: номер семестра

### Prediction

Один общий прогноз на студента (`subject=None`). Поля:
- `avg_grade` — средний накопленный балл
- `attendance_pct` — общая посещаемость %
- `activity_pct` — используется как прогнозируемый балл (переиспользованное поле)
- `predicted_score` — итоговый прогнозируемый балл
- `risk_level` — low / medium / high
- `risk_factors`, `recommendations`, `tips` — JSON-списки строк

---

## Текущий алгоритм прогнозирования (calculator.py)

**Упрощённый, на доработке.** Логика:

1. Для каждого SubjectRecord: `predicted_exam = round((accumulated / 70) * 25)`
2. `predicted_final = accumulated + predicted_exam` (экзамен) или `accumulated` (зачёт)
3. Среднее `avg_final` по всем предметам → `predicted_score`
4. grade5 по порогам → risk_level по grade5
5. Rule-based факторы риска (только по посещаемости и avg_acc)

**Слабые места:**
- Линейная проекция экзамена без учёта тренда аттестаций
- Простое среднее без учёта веса предметов (часов)
- Риск только по итоговому баллу, не по отдельным компонентам
- Посещаемость учитывается только общая, не по предметам
- Нет учёта динамики (att1 vs att2)
- Рекомендации generic, без конкретных цифр

---

## Триггеры пересчёта прогноза

Автоматически в `grades/views.py` при создании/изменении/удалении:
- SubjectRecord → `recalculate_prediction(student)`
- Attendance → `recalculate_prediction(student)`

Ручной пересчёт всех: POST на prediction_list вызывает `recalculate_all()`.

---

## Соглашения

- Язык интерфейса и комментариев: **русский**
- Шаблоны: `templates/<app>/<template>.html`
- URL-пространства: `accounts/`, `students/`, `grades/`, `predictions/`, `analytics/`
- Миграции создавать стандартно через `manage.py makemigrations`
- `activity_pct` в модели Prediction — misnamed field, де-факто хранит predicted_score (не трогать без рефакторинга модели)
