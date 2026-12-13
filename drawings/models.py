from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from projects.models import Project, Task


class Drawing(models.Model):
    """Чертёж проекта с версионированием и статусом актуальности."""

    class Status(models.TextChoices):
        CURRENT = 'CURRENT', 'Актуальный'
        ARCHIVED = 'ARCHIVED', 'В архиве'
        CANCELLED = 'CANCELLED', 'Отменён'

    class Section(models.TextChoices):
        AR = 'AR', 'АР — архитектурные решения'
        KR = 'KR', 'КР — конструктивные решения'
        OV = 'OV', 'ОВ — отопление и вентиляция'
        VK = 'VK', 'ВК — водоснабжение и канализация'
        EOM = 'EOM', 'ЭОМ — электрооборудование и освещение'

    project = models.ForeignKey(
        Project, verbose_name='Проект', related_name='drawings', on_delete=models.CASCADE,
    )
    title = models.CharField('Название чертежа', max_length=255)
    file = models.FileField('Файл чертежа', upload_to='drawings/%Y/%m/')
    version = models.PositiveIntegerField('Версия', default=1)
    revision_date = models.DateField('Дата ревизии', auto_now_add=True)
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name='Кто загрузил',
        related_name='uploaded_drawings', on_delete=models.SET_NULL,
        null=True, blank=True,
    )
    status = models.CharField(
        'Статус', max_length=20, choices=Status.choices,
        default=Status.CURRENT, db_index=True,
    )
    cancelled_at = models.DateTimeField('Дата отмены', null=True, blank=True)
    cancelled_reason = models.TextField('Причина отмены', blank=True)
    floor = models.CharField('Этаж', max_length=50, blank=True)
    section = models.CharField('Раздел', max_length=10, choices=Section.choices, blank=True)

    class Meta:
        verbose_name = 'Чертёж'
        verbose_name_plural = 'Чертежи'
        ordering = ['-revision_date', '-version']
        indexes = [
            models.Index(fields=['project', 'status'], name='drawing_project_status_idx'),
        ]

    def __str__(self):
        section = f' [{self.section}]' if self.section else ''
        return f'{self.title}{section} — вер. {self.version}'

    @property
    def is_current(self):
        return self.status == self.Status.CURRENT

    @property
    def is_image(self):
        name = (self.file.name or '').lower()
        return name.endswith(('.png', '.jpg', '.jpeg', '.gif', '.webp', '.bmp'))

    @property
    def is_pdf(self):
        return (self.file.name or '').lower().endswith('.pdf')

    @property
    def marks_count(self):
        return self.marks.count()


class DrawingMark(models.Model):
    """Отметка (точка) на чертеже, координаты — в процентах от размера изображения."""

    drawing = models.ForeignKey(
        Drawing, verbose_name='Чертёж', related_name='marks', on_delete=models.CASCADE,
    )
    x_position = models.FloatField(
        'Позиция X, %', validators=[MinValueValidator(0), MaxValueValidator(100)],
    )
    y_position = models.FloatField(
        'Позиция Y, %', validators=[MinValueValidator(0), MaxValueValidator(100)],
    )
    task = models.ForeignKey(
        Task, verbose_name='Связанная задача', related_name='drawing_marks',
        on_delete=models.SET_NULL, null=True, blank=True,
    )
    class MarkType(models.TextChoices):
        DEFECT = 'DEFECT', 'Дефект'
        WORK = 'WORK', 'Работа'
        INSPECTION = 'INSPECTION', 'Проверка'

    mark_type = models.CharField(
        'Тип отметки', max_length=20, choices=MarkType.choices,
        default=MarkType.WORK, db_index=True,
    )
    comment = models.TextField('Комментарий', blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name='Автор отметки',
        related_name='drawing_marks', on_delete=models.SET_NULL,
        null=True, blank=True,
    )
    created_at = models.DateTimeField('Создана', auto_now_add=True)

    class Meta:
        verbose_name = 'Отметка на чертеже'
        verbose_name_plural = 'Отметки на чертежах'
        ordering = ['created_at']
        constraints = [
            models.CheckConstraint(
                check=models.Q(x_position__gte=0, x_position__lte=100),
                name='drawingmark_x_range',
            ),
            models.CheckConstraint(
                check=models.Q(y_position__gte=0, y_position__lte=100),
                name='drawingmark_y_range',
            ),
        ]

    def __str__(self):
        return f'Отметка ({self.x_position:.1f}%, {self.y_position:.1f}%) на «{self.drawing.title}»'


class DrawingReview(models.Model):
    """Рецензия специалиста на чертёж: оценка и наличие замечаний."""

    drawing = models.ForeignKey(
        Drawing, verbose_name='Чертёж', related_name='reviews', on_delete=models.CASCADE,
    )
    reviewer = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name='Проверяющий',
        related_name='drawing_reviews', on_delete=models.CASCADE,
    )
    rating = models.IntegerField(
        'Оценка', validators=[MinValueValidator(1), MaxValueValidator(5)],
        help_text='От 1 до 5',
    )
    quality_rating = models.IntegerField(
        'Качество чертежа', null=True, blank=True,
        validators=[MinValueValidator(1), MaxValueValidator(5)],
    )
    clarity_rating = models.IntegerField(
        'Понятность для рабочих', null=True, blank=True,
        validators=[MinValueValidator(1), MaxValueValidator(5)],
    )
    comment = models.TextField('Комментарий', blank=True)
    has_issues = models.BooleanField('Есть критические проблемы', default=False)
    created_at = models.DateTimeField('Создана', auto_now_add=True)

    class Meta:
        verbose_name = 'Рецензия на чертёж'
        verbose_name_plural = 'Рецензии на чертежи'
        ordering = ['-created_at']
        unique_together = ('drawing', 'reviewer')

    def __str__(self):
        issues = ' (есть замечания)' if self.has_issues else ''
        return f'Рецензия {self.reviewer.display_name}: {self.rating}/5{issues}'