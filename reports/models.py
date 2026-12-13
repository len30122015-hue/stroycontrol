from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from projects.models import Project, Task


class Photo(models.Model):
    """Фотография с объекта. К отчётам привязывается через DailyReport.photos."""

    file = models.ImageField('Файл фото', upload_to='photos/%Y/%m/')
    caption = models.CharField('Подпись', max_length=255, blank=True)
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name='Кто загрузил',
        related_name='uploaded_photos', on_delete=models.SET_NULL,
        null=True, blank=True,
    )
    uploaded_at = models.DateTimeField('Загружено', auto_now_add=True)
    latitude = models.FloatField('Широта съёмки', null=True, blank=True)
    longitude = models.FloatField('Долгота съёмки', null=True, blank=True)

    class Meta:
        verbose_name = 'Фотография'
        verbose_name_plural = 'Фотографии'
        ordering = ['-uploaded_at']

    def __str__(self):
        return self.caption or f'Фото №{self.pk} от {self.uploaded_at:%d.%m.%Y}' if self.pk else 'Новое фото'

    @property
    def has_geotag(self):
        return self.latitude is not None and self.longitude is not None


class DailyReport(models.Model):
    """Журнал прораба по объекту или короткий отчёт рабочего за смену."""

    project = models.ForeignKey(
        Project, verbose_name='Проект', related_name='reports', on_delete=models.CASCADE,
    )
    report_date = models.DateField('Дата отчёта', db_index=True)
    weather = models.CharField('Погода', max_length=100, blank=True)
    completed_works = models.TextField('Выполненные работы', blank=True)
    materials_used = models.TextField('Израсходованные материалы', blank=True)
    problems = models.TextField('Проблемы и простои', blank=True)
    plans_tomorrow = models.TextField('Планы на завтра', blank=True)
    workers_count = models.PositiveIntegerField('Рабочих на объекте', default=0)
    reported_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name='Отчёт составил',
        related_name='daily_reports', on_delete=models.SET_NULL,
        null=True, blank=True,
    )
    photos = models.ManyToManyField(
        Photo, verbose_name='Фотографии', related_name='daily_reports', blank=True,
    )
    created_at = models.DateTimeField('Создан', auto_now_add=True)

    class Meta:
        verbose_name = 'Ежедневный отчёт'
        verbose_name_plural = 'Ежедневные отчёты'
        ordering = ['-report_date', '-created_at']
        unique_together = ('project', 'report_date', 'reported_by')
        indexes = [
            models.Index(fields=['project', 'report_date'], name='report_project_date_idx'),
        ]

    def __str__(self):
        return f'Отчёт по «{self.project.name}» за {self.report_date:%d.%m.%Y}'


class WorkRecord(models.Model):
    """Запись о выработке рабочего за день (объём + часы + качество)."""

    worker = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name='Рабочий',
        related_name='work_records', on_delete=models.CASCADE,
        limit_choices_to={'role': 'WORKER'},
    )
    project = models.ForeignKey(
        Project, verbose_name='Проект', related_name='work_records', on_delete=models.CASCADE,
    )
    task = models.ForeignKey(
        Task, verbose_name='Задача', related_name='work_records',
        on_delete=models.SET_NULL, null=True, blank=True,
    )
    date = models.DateField('Дата', db_index=True)
    hours_worked = models.FloatField(
        'Отработано часов', validators=[MinValueValidator(0), MaxValueValidator(24)],
    )
    work_type = models.CharField('Вид работ', max_length=100)
    volume_completed = models.FloatField('Выполненный объём', default=0)
    unit = models.CharField('Единица измерения', max_length=20, blank=True, help_text='м², м³, шт., т…')
    quality_rating = models.IntegerField(
        'Оценка качества', null=True, blank=True,
        validators=[MinValueValidator(1), MaxValueValidator(5)],
        help_text='От 1 до 5, выставляет прораб',
    )
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name='Кто подтвердил',
        related_name='approved_work_records', on_delete=models.SET_NULL,
        null=True, blank=True,
    )
    created_at = models.DateTimeField('Создана', auto_now_add=True)

    class Meta:
        verbose_name = 'Запись о выработке'
        verbose_name_plural = 'Записи о выработке'
        ordering = ['-date', '-created_at']
        indexes = [
            models.Index(fields=['worker', 'date'], name='workrecord_worker_date_idx'),
            models.Index(fields=['project', 'date'], name='workrecord_project_date_idx'),
        ]
        constraints = [
            models.CheckConstraint(
                check=models.Q(hours_worked__gte=0, hours_worked__lte=24),
                name='workrecord_hours_range',
            ),
        ]

    def __str__(self):
        volume = f'{self.volume_completed:g} {self.unit}'.strip()
        return f'{self.worker.display_name}: {self.work_type} — {volume} ({self.date:%d.%m.%Y})'

    @property
    def is_approved(self):
        return self.approved_by_id is not None


class Timesheet(models.Model):
    """Сводный табель рабочего за месяц."""

    class Status(models.TextChoices):
        DRAFT = 'DRAFT', 'Черновик'
        SUBMITTED = 'SUBMITTED', 'Отправлен на проверку'
        APPROVED = 'APPROVED', 'Утверждён'
        REJECTED = 'REJECTED', 'Отклонён'

    worker = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name='Рабочий',
        related_name='timesheets', on_delete=models.CASCADE,
        limit_choices_to={'role': 'WORKER'},
    )
    month = models.PositiveIntegerField(
        'Месяц', validators=[MinValueValidator(1), MaxValueValidator(12)],
    )
    year = models.PositiveIntegerField('Год', validators=[MinValueValidator(2000)])
    total_hours = models.FloatField('Всего часов', default=0)
    total_days = models.PositiveIntegerField('Всего дней', default=0)
    overtime_hours = models.FloatField('Сверхурочные часы', default=0)
    status = models.CharField(
        'Статус', max_length=20, choices=Status.choices, default=Status.DRAFT, db_index=True,
    )
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name='Кто утвердил',
        related_name='approved_timesheets', on_delete=models.SET_NULL,
        null=True, blank=True,
    )

    class Meta:
        verbose_name = 'Табель'
        verbose_name_plural = 'Табели'
        ordering = ['-year', '-month', 'worker']
        unique_together = ('worker', 'month', 'year')
        constraints = [
            models.CheckConstraint(
                check=models.Q(month__gte=1, month__lte=12),
                name='timesheet_month_range',
            ),
        ]

    def __str__(self):
        return f'Табель {self.worker.display_name} — {self.month:02d}/{self.year}'

    MONTH_NAMES = {
        1: 'Январь', 2: 'Февраль', 3: 'Март', 4: 'Апрель',
        5: 'Май', 6: 'Июнь', 7: 'Июль', 8: 'Август',
        9: 'Сентябрь', 10: 'Октябрь', 11: 'Ноябрь', 12: 'Декабрь',
    }

    @property
    def month_name(self):
        return self.MONTH_NAMES.get(self.month, '—')

    @property
    def regular_hours(self):
        return max(0.0, self.total_hours - self.overtime_hours)