from django.db import models


class Faculty(models.Model):
    name = models.CharField(max_length=200, unique=True, verbose_name='Название факультета')
    short_name = models.CharField(max_length=20, verbose_name='Аббревиатура')
    description = models.TextField(blank=True, verbose_name='Описание')

    class Meta:
        verbose_name = 'Факультет'
        verbose_name_plural = 'Факультеты'
        ordering = ['name']

    def __str__(self):
        return self.short_name


class Group(models.Model):
    name = models.CharField(max_length=50, unique=True, verbose_name='Название группы')
    faculty = models.ForeignKey(
        Faculty, on_delete=models.CASCADE, related_name='groups', verbose_name='Факультет'
    )
    year_start = models.PositiveIntegerField(verbose_name='Год поступления')
    course = models.PositiveSmallIntegerField(verbose_name='Курс', default=1)

    class Meta:
        verbose_name = 'Группа'
        verbose_name_plural = 'Группы'
        ordering = ['name']

    def __str__(self):
        return self.name

    def student_count(self):
        return self.students.count()


class Student(models.Model):
    GENDER_MALE = 'M'
    GENDER_FEMALE = 'F'
    GENDER_CHOICES = [(GENDER_MALE, 'Мужской'), (GENDER_FEMALE, 'Женский')]

    last_name = models.CharField(max_length=100, verbose_name='Фамилия')
    first_name = models.CharField(max_length=100, verbose_name='Имя')
    patronymic = models.CharField(max_length=100, blank=True, verbose_name='Отчество')
    group = models.ForeignKey(
        Group, on_delete=models.CASCADE, related_name='students', verbose_name='Группа'
    )
    gender = models.CharField(max_length=1, choices=GENDER_CHOICES, verbose_name='Пол')
    birth_date = models.DateField(null=True, blank=True, verbose_name='Дата рождения')
    enrollment_year = models.PositiveIntegerField(verbose_name='Год поступления')
    student_id = models.CharField(max_length=20, unique=True, verbose_name='Студенческий билет')
    email = models.EmailField(blank=True, verbose_name='Email')
    phone = models.CharField(max_length=20, blank=True, verbose_name='Телефон')
    is_active = models.BooleanField(default=True, verbose_name='Активен')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Студент'
        verbose_name_plural = 'Студенты'
        ordering = ['last_name', 'first_name']

    def __str__(self):
        return self.full_name

    @property
    def full_name(self):
        parts = [self.last_name, self.first_name, self.patronymic]
        return ' '.join(p for p in parts if p)

    def get_avg_grade(self):
        """Средний накопленный балл по всем оценочным листам."""
        from grades.models import SubjectRecord
        records = list(SubjectRecord.objects.filter(student=self))
        if not records:
            return None
        return round(sum(r.accumulated_score for r in records) / len(records), 1)

    def get_attendance_pct(self):
        from grades.models import Attendance
        records = Attendance.objects.filter(student=self)
        total = records.count()
        if total == 0:
            return None
        present = records.filter(present=True).count()
        return round(present / total * 100, 1)
