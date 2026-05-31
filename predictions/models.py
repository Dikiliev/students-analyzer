from django.db import models
from students.models import Student
from grades.models import Subject


class Prediction(models.Model):
    RISK_LOW = 'low'
    RISK_MEDIUM = 'medium'
    RISK_HIGH = 'high'

    RISK_CHOICES = [
        (RISK_LOW, 'Низкий'),
        (RISK_MEDIUM, 'Средний'),
        (RISK_HIGH, 'Высокий'),
    ]

    student = models.ForeignKey(
        Student, on_delete=models.CASCADE, related_name='predictions', verbose_name='Студент'
    )
    subject = models.ForeignKey(
        Subject, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='predictions', verbose_name='Предмет (если по предмету)'
    )
    # Входные данные
    avg_grade = models.DecimalField(max_digits=5, decimal_places=2, verbose_name='Средняя оценка')
    attendance_pct = models.DecimalField(max_digits=5, decimal_places=2, verbose_name='Посещаемость %')
    activity_pct = models.DecimalField(max_digits=5, decimal_places=2, verbose_name='Активность %')
    # Результат
    predicted_score = models.DecimalField(max_digits=5, decimal_places=2, verbose_name='Прогнозируемый балл')
    confidence_score = models.DecimalField(
        max_digits=5, decimal_places=1, default=0,
        verbose_name='Уверенность прогноза %'
    )
    historical_baseline = models.DecimalField(
        max_digits=5, decimal_places=2, null=True, blank=True,
        verbose_name='Исторический базлайн'
    )
    baseline_deviation = models.DecimalField(
        max_digits=5, decimal_places=2, null=True, blank=True,
        verbose_name='Отклонение от базлайна'
    )
    risk_level = models.CharField(max_length=10, choices=RISK_CHOICES, verbose_name='Уровень риска')
    risk_factors = models.JSONField(default=list, blank=True, verbose_name='Факторы риска')
    recommendations = models.JSONField(default=list, blank=True, verbose_name='Рекомендации')
    tips = models.JSONField(default=list, blank=True, verbose_name='Советы')
    calculated_at = models.DateTimeField(auto_now=True, verbose_name='Дата расчёта')

    class Meta:
        verbose_name = 'Прогноз'
        verbose_name_plural = 'Прогнозы'
        ordering = ['-calculated_at']
        # один прогноз на студента (общий)
        unique_together = ('student', 'subject')

    def __str__(self):
        return f'{self.student} — {self.predicted_score} ({self.get_risk_level_display()})'

    @property
    def risk_badge(self):
        return {
            self.RISK_LOW: 'success',
            self.RISK_MEDIUM: 'warning',
            self.RISK_HIGH: 'danger',
        }.get(self.risk_level, 'secondary')

    @property
    def risk_icon(self):
        return {
            self.RISK_LOW: '🟢',
            self.RISK_MEDIUM: '🟡',
            self.RISK_HIGH: '🔴',
        }.get(self.risk_level, '⚪')
