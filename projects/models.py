from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone


class Project(models.Model):
    """Строительный объект города: точка на карте, бюджет, сроки, участники."""

    class Status(models.TextChoices):
        PLANNING = 'PLANNING', 'Планируется'
        IN_PROGRESS = 'IN_PROGRESS', 'В работе'
        ON_HOLD = 'ON_HOLD', 'Приостановлен'
        COMPLETED = 'COMPLETED', 'Завершён'
        CANCELLED = 'CANCELLED', 'Отменён'

    name = models.CharField('Название', max_length=200)
    address = models.CharField('Адрес', max_length=255)
    latitude = models.FloatField('Широта', help_text='Координата для карты, например 55.7558')
    longitude = models.FloatField('Долгота', help_text='Координата для карты, например 37.6173')
    description = models.TextField('Описание', blank=True)
    before_photo = models.ImageField(
        'Фото до начала работ', upload_to='projects/before/',
        blank=True,
        help_text='Снимок площадки до стройки. Пара к последнему фото отчёта на публичной карте.',
    )
    status = models.CharField(
        'Статус', max_length=20, choices=Status.choices,
        default=Status.PLANNING, db_index=True,
    )
    planned_start_date = models.DateField('Плановая дата начала')
    planned_end_date = models.DateField('Плановая дата окончания')
    actual_end_date = models.DateField('Фактическая дата окончания', null=True, blank=True)
    budget = models.DecimalField(
        'Бюджет, ₽', max_digits=15, decimal_places=2, default=0,
        validators=[MinValueValidator(0)],
    )
    spent_budget = models.DecimalField(
        'Израсходовано, ₽', max_digits=15, decimal_places=2, default=0,
        validators=[MinValueValidator(0)],
    )
    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name='Заказчик (администрация)',
        related_name='customer_projects', on_delete=models.SET_NULL,
        null=True, blank=True, limit_choices_to={'role': 'ADMIN'},
    )
    contractor = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name='Подрядчик (прораб)',
        related_name='contractor_projects', on_delete=models.SET_NULL,
        null=True, blank=True, limit_choices_to={'role': 'CONTRACTOR'},
    )
    created_at = models.DateTimeField('Создан', auto_now_add=True)
    updated_at = models.DateTimeField('Обновлён', auto_now=True)

    class Meta:
        verbose_name = 'Проект'
        verbose_name_plural = 'Проекты'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['status', 'planned_end_date'], name='project_status_end_idx'),
            models.Index(fields=['latitude', 'longitude'], name='project_coords_idx'),
        ]

    def __str__(self):
        return f'{self.name} — {self.address}'

    @property
    def coordinates(self):
        """Координаты в формате Leaflet: [lat, lng]."""
        return [self.latitude, self.longitude]

    @property
    def progress_percent(self):
        """Средний фактический прогресс по этапам проекта."""
        stages = list(self.stages.all())
        if not stages:
            return 0
        return round(sum(stage.actual_progress for stage in stages) / len(stages))

    @property
    def budget_spent_percent(self):
        if not self.budget:
            return 0
        return round(float(self.spent_budget) / float(self.budget) * 100, 1)

    @property
    def is_overdue(self):
        return (
            self.status not in (self.Status.COMPLETED, self.Status.CANCELLED)
            and self.planned_end_date < timezone.localdate()
        )


class Stage(models.Model):
    """Этап строительства (котлован, фундамент, каркас, отделка и т. д.)."""

    class Status(models.TextChoices):
        NOT_STARTED = 'NOT_STARTED', 'Не начат'
        IN_PROGRESS = 'IN_PROGRESS', 'В работе'
        COMPLETED = 'COMPLETED', 'Завершён'
        DELAYED = 'DELAYED', 'Отстаёт от графика'

    project = models.ForeignKey(
        Project, verbose_name='Проект', related_name='stages', on_delete=models.CASCADE,
    )
    name = models.CharField('Название этапа', max_length=200)
    description = models.TextField('Описание', blank=True)
    order = models.PositiveIntegerField('Порядок', default=0)
    planned_progress = models.IntegerField(
        'Плановый прогресс, %', default=0,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
    )
    actual_progress = models.IntegerField(
        'Фактический прогресс, %', default=0,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
    )
    planned_start_date = models.DateField('Плановая дата начала')
    planned_end_date = models.DateField('Плановая дата окончания')
    actual_start_date = models.DateField('Фактическая дата начала', null=True, blank=True)
    actual_end_date = models.DateField('Фактическая дата окончания', null=True, blank=True)
    status = models.CharField(
        'Статус', max_length=20, choices=Status.choices,
        default=Status.NOT_STARTED, db_index=True,
    )

    class Meta:
        verbose_name = 'Этап'
        verbose_name_plural = 'Этапы'
        ordering = ['order', 'planned_start_date', 'id']
        indexes = [
            models.Index(fields=['project', 'order'], name='stage_project_order_idx'),
        ]
        constraints = [
            models.CheckConstraint(
                check=models.Q(planned_progress__gte=0, planned_progress__lte=100),
                name='stage_planned_progress_range',
            ),
            models.CheckConstraint(
                check=models.Q(actual_progress__gte=0, actual_progress__lte=100),
                name='stage_actual_progress_range',
            ),
        ]

    def __str__(self):
        return f'{self.order}. {self.name}'

    @property
    def progress_delta(self):
        """Отставание от плана в процентных пунктах (отрицательное = отстаём)."""
        return self.actual_progress - self.planned_progress

    @property
    def is_overdue(self):
        return (
            self.status != self.Status.COMPLETED
            and self.planned_end_date < timezone.localdate()
        )


class Task(models.Model):
    """Задача, дефект или проверка на объекте."""

    class TaskType(models.TextChoices):
        DEFECT = 'DEFECT', 'Дефект'
        WORK = 'WORK', 'Работа'
        INSPECTION = 'INSPECTION', 'Проверка'

    class Priority(models.TextChoices):
        LOW = 'LOW', 'Низкий'
        MEDIUM = 'MEDIUM', 'Средний'
        HIGH = 'HIGH', 'Высокий'
        CRITICAL = 'CRITICAL', 'Критический'

    class Status(models.TextChoices):
        OPEN = 'OPEN', 'Открыта'
        IN_PROGRESS = 'IN_PROGRESS', 'В работе'
        RESOLVED = 'RESOLVED', 'Решена'
        CLOSED = 'CLOSED', 'Закрыта'

    project = models.ForeignKey(
        Project, verbose_name='Проект', related_name='tasks', on_delete=models.CASCADE,
    )
    stage = models.ForeignKey(
        Stage, verbose_name='Этап', related_name='tasks', on_delete=models.SET_NULL,
        null=True, blank=True,
    )
    title = models.CharField('Заголовок', max_length=255)
    description = models.TextField('Описание', blank=True)
    task_type = models.CharField(
        'Тип', max_length=20, choices=TaskType.choices, default=TaskType.WORK, db_index=True,
    )
    priority = models.CharField(
        'Приоритет', max_length=20, choices=Priority.choices,
        default=Priority.MEDIUM, db_index=True,
    )
    status = models.CharField(
        'Статус', max_length=20, choices=Status.choices,
        default=Status.OPEN, db_index=True,
    )
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name='Исполнитель',
        related_name='assigned_tasks', on_delete=models.SET_NULL,
        null=True, blank=True,
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name='Автор',
        related_name='created_tasks', on_delete=models.SET_NULL,
        null=True, blank=True,
    )
    due_date = models.DateField('Срок выполнения', null=True, blank=True)
    completed_at = models.DateTimeField('Выполнена', null=True, blank=True)
    created_at = models.DateTimeField('Создана', auto_now_add=True)
    updated_at = models.DateTimeField('Обновлена', auto_now=True)

    class Meta:
        verbose_name = 'Задача'
        verbose_name_plural = 'Задачи'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['status', 'priority'], name='task_status_priority_idx'),
            models.Index(fields=['project', 'status'], name='task_project_status_idx'),
        ]

    def __str__(self):
        return f'[{self.get_task_type_display()}] {self.title}'

    @property
    def is_overdue(self):
        return (
            self.due_date is not None
            and self.status not in (self.Status.RESOLVED, self.Status.CLOSED)
            and self.due_date < timezone.localdate()
        )

    @property
    def is_active(self):
        return self.status in (self.Status.OPEN, self.Status.IN_PROGRESS)


class StatusHistory(models.Model):
    """Журнал изменений любых значимых полей проекта, этапа или задачи."""

    project = models.ForeignKey(
        Project, verbose_name='Проект', related_name='status_history',
        on_delete=models.CASCADE, null=True, blank=True,
    )
    task = models.ForeignKey(
        Task, verbose_name='Задача', related_name='status_history',
        on_delete=models.CASCADE, null=True, blank=True,
    )
    stage = models.ForeignKey(
        Stage, verbose_name='Этап', related_name='status_history',
        on_delete=models.CASCADE, null=True, blank=True,
    )
    field_name = models.CharField('Изменённое поле', max_length=50)
    old_value = models.CharField('Старое значение', max_length=255, blank=True)
    new_value = models.CharField('Новое значение', max_length=255, blank=True)
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name='Кто изменил',
        related_name='status_changes', on_delete=models.SET_NULL,
        null=True, blank=True,
    )
    changed_at = models.DateTimeField('Когда изменено', auto_now_add=True)
    comment = models.TextField('Комментарий', blank=True)

    class Meta:
        verbose_name = 'Запись истории изменений'
        verbose_name_plural = 'История изменений'
        ordering = ['-changed_at']
        indexes = [
            models.Index(fields=['field_name', 'changed_at'], name='history_field_date_idx'),
        ]

    def __str__(self):
        target = self.project or self.task or self.stage or 'объект удалён'
        return f'{self.field_name}: {self.old_value or "—"} → {self.new_value or "—"} ({target})'


class Notification(models.Model):
    """Уведомление пользователю о событии в системе."""

    class NotificationType(models.TextChoices):
        TASK_ASSIGNED = 'TASK_ASSIGNED', 'Назначена задача'
        STATUS_CHANGED = 'STATUS_CHANGED', 'Изменён статус'
        DEADLINE_APPROACHING = 'DEADLINE_APPROACHING', 'Приближается срок'
        COMMENT_ADDED = 'COMMENT_ADDED', 'Добавлен комментарий'
        DRAWING_UPDATED = 'DRAWING_UPDATED', 'Обновлён чертёж'
        LEVEL_UP = 'LEVEL_UP', 'Новый уровень'
        REWARD = 'REWARD', 'Поощрение'

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name='Получатель',
        related_name='notifications', on_delete=models.CASCADE,
    )
    notification_type = models.CharField(
        'Тип уведомления', max_length=30,
        choices=NotificationType.choices, db_index=True,
    )
    title = models.CharField('Заголовок', max_length=255)
    message = models.TextField('Сообщение')
    related_project = models.ForeignKey(
        Project, verbose_name='Связанный проект', related_name='notifications',
        on_delete=models.SET_NULL, null=True, blank=True,
    )
    related_task = models.ForeignKey(
        Task, verbose_name='Связанная задача', related_name='notifications',
        on_delete=models.SET_NULL, null=True, blank=True,
    )
    is_read = models.BooleanField('Прочитано', default=False, db_index=True)
    created_at = models.DateTimeField('Создано', auto_now_add=True)

    class Meta:
        verbose_name = 'Уведомление'
        verbose_name_plural = 'Уведомления'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['user', 'is_read'], name='notification_user_read_idx'),
        ]

    def __str__(self):
        return f'{self.get_notification_type_display()}: {self.title}'


class Comment(models.Model):
    """Комментарий к проекту или задаче."""

    project = models.ForeignKey(
        Project, verbose_name='Проект', related_name='comments',
        on_delete=models.CASCADE, null=True, blank=True,
    )
    task = models.ForeignKey(
        Task, verbose_name='Задача', related_name='comments',
        on_delete=models.CASCADE, null=True, blank=True,
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name='Автор',
        related_name='comments', on_delete=models.CASCADE,
    )
    text = models.TextField('Текст комментария')
    created_at = models.DateTimeField('Создан', auto_now_add=True)
    updated_at = models.DateTimeField('Обновлён', auto_now=True)

    class Meta:
        verbose_name = 'Комментарий'
        verbose_name_plural = 'Комментарии'
        ordering = ['-created_at']

    def __str__(self):
        return f'Комментарий {self.author.display_name}: {self.text[:50]}'

    @property
    def short_text(self):
        return self.text if len(self.text) <= 80 else f'{self.text[:80]}…'


# Регистрирует модель в app registry (класс лежит отдельно, рабочие модели выше не менялись).
from .subscriptions import ProjectSubscription  # noqa: E402,F401