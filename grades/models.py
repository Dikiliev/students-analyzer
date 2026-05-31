from django.db import models
from students.models import Student


class Subject(models.Model):
    TYPE_EXAM = 'exam'
    TYPE_ZACHOT = 'zachot'
    TYPE_CHOICES = [
        (TYPE_EXAM, 'Экзамен'),
        (TYPE_ZACHOT, 'Зачёт'),
    ]

    name = models.CharField(max_length=200, verbose_name='Название предмета')
    short_name = models.CharField(max_length=50, verbose_name='Краткое название')
    subject_type = models.CharField(
        max_length=10, choices=TYPE_CHOICES, default=TYPE_EXAM, verbose_name='Форма контроля'
    )
    hours = models.PositiveIntegerField(default=72, verbose_name='Часов')
    semester = models.PositiveSmallIntegerField(verbose_name='Семестр')

    class Meta:
        verbose_name = 'Предмет'
        verbose_name_plural = 'Предметы'
        ordering = ['semester', 'name']

    def __str__(self):
        return f'{self.short_name} ({self.get_subject_type_display()}, сем. {self.semester})'


class SubjectRecord(models.Model):
    """Оценочный лист студента по предмету за семестр (БРС)."""

    ATTESTATION_CHOICES = [
        (0, '0 — не сдана'),
        (6, '6'),
        (8, '8'),
        (10, '10 — отлично'),
    ]
    CURRENT_GRADE_CHOICES = [
        (2, '2 — неудовлетворительно'),
        (3, '3 — удовлетворительно'),
        (4, '4 — хорошо'),
        (5, '5 — отлично'),
    ]

    student = models.ForeignKey(
        Student, on_delete=models.CASCADE,
        related_name='subject_records', verbose_name='Студент'
    )
    subject = models.ForeignKey(
        Subject, on_delete=models.CASCADE,
        related_name='subject_records', verbose_name='Предмет'
    )
    semester = models.PositiveSmallIntegerField(verbose_name='Семестр')

    # --- Компоненты накопительного балла ---
    # Аттестации (0, 6, 8, 10 — за каждую, итого max 20)
    # None = аттестация ещё не проводилась (отличается от 0 = не сдана)
    attestation1 = models.SmallIntegerField(
        choices=ATTESTATION_CHOICES, null=True, blank=True, default=None,
        verbose_name='Аттестация 1'
    )
    attestation2 = models.SmallIntegerField(
        choices=ATTESTATION_CHOICES, null=True, blank=True, default=None,
        verbose_name='Аттестация 2'
    )
    # Средний балл по текущему контролю (2–5)
    current_grade = models.SmallIntegerField(
        choices=CURRENT_GRADE_CHOICES, null=True, blank=True,
        verbose_name='Средний балл текущего контроля'
    )
    # Бонусные баллы (0–5)
    bonus_points = models.PositiveSmallIntegerField(
        default=0, verbose_name='Бонусные баллы'
    )
    # Баллы за экзамен (0–30, только для subject_type='exam')
    exam_score = models.SmallIntegerField(
        null=True, blank=True, verbose_name='Баллы за экзамен (0–30)'
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Оценочный лист'
        verbose_name_plural = 'Оценочные листы'
        unique_together = ('student', 'subject', 'semester')
        ordering = ['-updated_at']

    def __str__(self):
        return f'{self.student} — {self.subject.short_name} (сем. {self.semester})'

    # ── Баллы за посещаемость (0–20) ──────────────────────────────────────
    @property
    def attendance_score(self):
        """Посещаемость%% − 80, но не меньше 0 и не больше 20."""
        records = Attendance.objects.filter(student=self.student, subject=self.subject)
        total = records.count()
        if total == 0:
            return 0
        pct = records.filter(present=True).count() / total * 100
        return max(0, min(20, int(pct) - 80))

    @property
    def attendance_pct(self):
        records = Attendance.objects.filter(student=self.student, subject=self.subject)
        total = records.count()
        if total == 0:
            return None
        return round(records.filter(present=True).count() / total * 100, 1)

    # ── Баллы за текущий контроль ──────────────────────────────────────────
    @property
    def current_grade_score(self):
        """2→0, 3→19, 4→22, 5→25"""
        return {2: 0, 3: 19, 4: 22, 5: 25}.get(self.current_grade, 0)

    # ── Накопленный балл (max 70) ──────────────────────────────────────────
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

    # ── Допуск ────────────────────────────────────────────────────────────
    @property
    def is_admitted(self):
        """Допуск к экзамену/зачёту от 40 баллов."""
        return self.accumulated_score >= 40

    @property
    def is_auto_pass(self):
        """Автомат: зачёт + накоплено ≥ 51."""
        return self.subject.subject_type == Subject.TYPE_ZACHOT and self.accumulated_score >= 51

    # ── Итоговый балл ─────────────────────────────────────────────────────
    @property
    def final_score(self):
        acc = self.accumulated_score
        if self.subject.subject_type == Subject.TYPE_ZACHOT:
            # Зачёт: итоговый = накопленный (экзамена нет)
            return acc
        else:
            # Экзамен: итоговый = накопленный + баллы за экзамен
            exam = self.exam_score if self.exam_score is not None else 0
            return min(acc + exam, 100)

    # ── Оценка по 5-балльной шкале ────────────────────────────────────────
    @property
    def grade_5(self):
        s = self.final_score
        if s >= 96:
            return 5
        elif s >= 76:
            return 4
        elif s >= 51:
            return 3
        else:
            return 2

    @property
    def grade_label(self):
        return {5: 'Отлично', 4: 'Хорошо', 3: 'Удовлетворительно', 2: 'Неудовлетворительно'}.get(self.grade_5, '—')

    @property
    def grade_badge(self):
        return {5: 'success', 4: 'primary', 3: 'warning', 2: 'danger'}.get(self.grade_5, 'secondary')

    # ── Статус допуска ────────────────────────────────────────────────────
    @property
    def admission_status(self):
        if not self.is_admitted:
            return ('danger', 'Не допущен')
        if self.is_auto_pass:
            return ('success', 'Автомат')
        if self.subject.subject_type == Subject.TYPE_ZACHOT:
            return ('warning', 'Нужно сдать зачёт')
        if self.exam_score is not None:
            return ('info', 'Экзамен сдан')
        return ('primary', 'Допущен к экзамену')


class Attendance(models.Model):
    student = models.ForeignKey(
        Student, on_delete=models.CASCADE,
        related_name='attendance', verbose_name='Студент'
    )
    subject = models.ForeignKey(
        Subject, on_delete=models.CASCADE,
        related_name='attendance', verbose_name='Предмет'
    )
    date = models.DateField(verbose_name='Дата занятия')
    present = models.BooleanField(default=True, verbose_name='Присутствовал')
    reason = models.CharField(max_length=200, blank=True, verbose_name='Причина отсутствия')

    class Meta:
        verbose_name = 'Посещаемость'
        verbose_name_plural = 'Посещаемость'
        ordering = ['-date']
        unique_together = ('student', 'subject', 'date')

    def __str__(self):
        status = 'присутствовал' if self.present else 'отсутствовал'
        return f'{self.student} — {self.subject.short_name} {self.date}: {status}'
