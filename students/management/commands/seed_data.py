"""
Seed-команда: заполняет БД реалистичными данными по системе БРС.

Запуск: python manage.py seed_data [--clear]
"""
import random
from datetime import date, timedelta
from django.core.management.base import BaseCommand
from django.db import transaction
from students.models import Faculty, Group, Student
from grades.models import Subject, SubjectRecord, Attendance
from predictions.calculator import recalculate_prediction

FACULTIES = [
    ('Факультет информационных технологий', 'ФИТ'),
    ('Факультет экономики и управления', 'ФЭУ'),
    ('Факультет естественных наук', 'ФЕН'),
]
GROUPS_PER_FACULTY = [
    ['ИТ-21', 'ИТ-22', 'ПИ-21'],
    ['ЭК-21', 'МЕН-22', 'БУХ-21'],
    ['МАТ-21', 'ФИЗ-22', 'ХИМ-21'],
]
SUBJECTS = [
    ('Математический анализ',       'МатАн',   'exam',   72, 1),
    ('Программирование на Python',   'Python',  'exam',   54, 1),
    ('Базы данных',                  'БД',      'exam',   54, 2),
    ('Линейная алгебра',             'ЛинАлг',  'zachot', 54, 1),
    ('Дискретная математика',        'ДискМат', 'zachot', 36, 1),
    ('Веб-технологии',               'Веб',     'exam',   36, 2),
    ('Операционные системы',         'ОС',      'zachot', 36, 2),
    ('Алгоритмы и структуры данных', 'АиСД',   'exam',   72, 2),
]
LAST_NAMES_M = ['Кадыров', 'Магомадов', 'Ибрагимов', 'Исмаилов', 'Алиев', 'Умаров', 'Джабраилов', 'Цакаев', 'Дадаев', 'Мусаев', 'Эдилов', 'Ахмадов', 'Хасанов']
LAST_NAMES_F = ['Кадырова', 'Магомадова', 'Ибрагимова', 'Исмаилова', 'Алиева', 'Умарова', 'Джабраилова', 'Цакаева', 'Дадаева', 'Мусаева', 'Эдилова', 'Ахмадова', 'Хасанова']
FIRST_NAMES_M = ['Магомед', 'Ахмед', 'Ибрагим', 'Хамзат', 'Ислам', 'Мансур', 'Турпал', 'Аслан', 'Рамзан', 'Сайди', 'Адам', 'Умар']
FIRST_NAMES_F = ['Амина', 'Марьям', 'Хава', 'Айшат', 'Мадина', 'Заира', 'Иман', 'Фатима', 'Петимат', 'Раяна', 'Хеди', 'Сумая']
PATRONYMICS_M = ['Магомедович', 'Ахмедович', 'Ибрагимович', 'Рамзанович', 'Асланович', 'Хамзатович', 'Исламович', 'Умарович', 'Мусаевич']
PATRONYMICS_F = ['Магомедовна', 'Ахмедовна', 'Ибрагимовна', 'Рамзановна', 'Аслановна', 'Хамзатовна', 'Исламовна', 'Умаровна', 'Мусаевна']


def weighted_current_grade(level):
    """Выбрать оценку (2–5) с вероятностью, зависящей от уровня студента (0–100)."""
    if level >= 80:
        return random.choices([5, 4], weights=[70, 30])[0]
    elif level >= 60:
        return random.choices([4, 5, 3], weights=[50, 30, 20])[0]
    elif level >= 40:
        return random.choices([3, 4, 2], weights=[60, 30, 10])[0]
    else:
        return random.choices([3, 2], weights=[60, 40])[0]


def weighted_attestation(level):
    if level >= 75:
        return random.choices([10, 8, 6], weights=[60, 30, 10])[0]
    elif level >= 50:
        return random.choices([8, 6, 10, 0], weights=[40, 40, 15, 5])[0]
    else:
        return random.choices([6, 8, 0], weights=[50, 30, 20])[0]


class Command(BaseCommand):
    help = 'Заполнить БД тестовыми данными (БРС)'

    def add_arguments(self, parser):
        parser.add_argument('--clear', action='store_true', help='Очистить перед заполнением')

    @transaction.atomic
    def handle(self, *args, **options):
        if options['clear']:
            self.stdout.write('Очищаю данные...')
            Attendance.objects.all().delete()
            SubjectRecord.objects.all().delete()
            Student.objects.all().delete()
            Group.objects.all().delete()
            Faculty.objects.all().delete()
            Subject.objects.all().delete()

        # Факультеты
        faculties = []
        for name, short in FACULTIES:
            f, _ = Faculty.objects.get_or_create(short_name=short, defaults={'name': name})
            faculties.append(f)

        # Группы
        groups = []
        for i, faculty in enumerate(faculties):
            for gname in GROUPS_PER_FACULTY[i]:
                g, _ = Group.objects.get_or_create(
                    name=gname, defaults={'faculty': faculty, 'year_start': 2022, 'course': 2}
                )
                groups.append(g)

        # Предметы
        subjects = []
        for name, short, stype, hours, sem in SUBJECTS:
            s, _ = Subject.objects.get_or_create(
                short_name=short,
                defaults={'name': name, 'subject_type': stype, 'hours': hours, 'semester': sem}
            )
            subjects.append(s)

        # Студенты
        students = []
        counter = 1
        for group in groups:
            for _ in range(random.randint(6, 8)):
                gender = random.choice(['M', 'F'])
                if gender == 'M':
                    ln, fn, pt = random.choice(LAST_NAMES_M), random.choice(FIRST_NAMES_M), random.choice(PATRONYMICS_M)
                else:
                    ln, fn, pt = random.choice(LAST_NAMES_F), random.choice(FIRST_NAMES_F), random.choice(PATRONYMICS_F)

                sid = f'2022{counter:04d}'
                counter += 1
                if Student.objects.filter(student_id=sid).exists():
                    continue
                s = Student.objects.create(
                    last_name=ln, first_name=fn, patronymic=pt,
                    group=group, gender=gender,
                    enrollment_year=2022, student_id=sid, is_active=True,
                )
                students.append(s)

        self.stdout.write(f'Создано студентов: {len(students)}')

        # Оценочные листы + посещаемость
        base_date = date(2023, 9, 1)

        for student in students:
            level = random.gauss(75, 15)   # базовый уровень студента 0–100
            level = max(30, min(98, level))

            for subject in random.sample(subjects, k=random.randint(4, len(subjects))):
                sem = subject.semester

                # Посещаемость: 16–24 занятия
                att_dates = random.sample(range(120), k=random.randint(16, 24))
                for day in att_dates:
                    att_date = base_date + timedelta(days=day)
                    # Чем выше уровень, тем чаще ходит
                    present = random.random() < max(0.65, min(0.98, level / 100 + 0.2))
                    try:
                        Attendance.objects.create(
                            student=student, subject=subject, date=att_date,
                            present=present,
                            reason='' if present else random.choice(['Болезнь', 'Уважит. причина', '']),
                        )
                    except Exception:
                        pass

                # Оценочный лист
                att1 = weighted_attestation(level)
                att2 = weighted_attestation(level)
                cg = weighted_current_grade(level)
                bonus = random.randint(0, 5) if level > 60 else random.randint(0, 2)

                # Считаем приближённый накопленный балл для определения exam_score
                # (attendance_score рассчитается из записей)
                cg_map = {2: 0, 3: 19, 4: 22, 5: 25}
                est_acc = min(att1 + att2 + cg_map[cg] + bonus + 10, 70)  # ~10 за посещ.

                exam_score = None
                if subject.subject_type == 'exam' and est_acc >= 40:
                    # Экзамен сдан с вероятностью 85%
                    if random.random() < 0.85:
                        max_exam = min(30, 100 - est_acc)
                        exam_raw = round((level / 100) * max_exam + random.gauss(0, 5))
                        exam_score = max(0, min(max_exam, exam_raw))

                try:
                    SubjectRecord.objects.create(
                        student=student, subject=subject, semester=sem,
                        attestation1=att1, attestation2=att2,
                        current_grade=cg, bonus_points=bonus,
                        exam_score=exam_score,
                    )
                except Exception:
                    pass

        # Прогнозы
        self.stdout.write('Рассчитываю прогнозы...')
        count = 0
        for student in students:
            try:
                recalculate_prediction(student)
                count += 1
            except Exception as e:
                pass

        msg = (
            f'\nГотово!\n'
            f'  Факультетов:  {Faculty.objects.count()}\n'
            f'  Групп:        {Group.objects.count()}\n'
            f'  Студентов:    {Student.objects.count()}\n'
            f'  Предметов:    {Subject.objects.count()}\n'
            f'  Оценочных листов: {SubjectRecord.objects.count()}\n'
            f'  Посещаемость: {Attendance.objects.count()} записей\n'
            f'  Прогнозов:    {count}\n'
        )
        self.stdout.write(self.style.SUCCESS(msg))
