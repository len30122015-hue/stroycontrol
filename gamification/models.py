from django.conf import settings
from django.db import models


class Badge(models.Model):
    """Достижение, которое может получить рабочий."""

    class Icon(models.TextChoices):
        TROPHY = 'trophy', 'Кубок'
        MEDAL = 'medal', 'Медаль'
        FLAME = 'flame', 'Огонь — серия дней'
        SHIELD = 'shield', 'Щит — работа без дефектов'
        BOLT = 'bolt', 'Молния — скорость'
        TARGET = 'target', 'Цель — точность'
        STAR = 'star', 'Звезда'
        CLOCK = 'clock', 'Часы — пунктуальность'

    name = models.CharField('Название', max_length=100)
    description = models.TextField('Описание')
    icon = models.CharField(
        'Иконка', max_length=50, choices=Icon.choices, default=Icon.TROPHY,
        help_text='Идентификатор SVG-иконки. Эмодзи не используются.',
    )
    requirement = models.TextField('Условие получения')
    xp_reward = models.PositiveIntegerField('Награда, XP', default=100)

    class Meta:
        verbose_name = 'Достижение'
        verbose_name_plural = 'Достижения'
        ordering = ['name']

    def __str__(self):
        return self.name


class WorkerProfile(models.Model):
    """Игровой профиль рабочего: уровень, опыт, статистика, достижения."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, verbose_name='Рабочий',
        related_name='worker_profile', on_delete=models.CASCADE,
    )
    level = models.PositiveIntegerField('Уровень', default=1)
    experience_points = models.PositiveIntegerField('Опыт (XP)', default=0)
    completed_tasks = models.PositiveIntegerField('Выполнено задач', default=0)
    on_time_tasks = models.PositiveIntegerField('Задач в срок', default=0)
    reports_submitted = models.PositiveIntegerField('Сдано отчётов', default=0)
    defects_fixed = models.PositiveIntegerField('Устранено дефектов', default=0)
    streak_days = models.PositiveIntegerField('Дней подряд на объекте', default=0)
    badges = models.ManyToManyField(
        Badge, verbose_name='Достижения', related_name='workers', blank=True,
    )
    rating = models.FloatField('Рейтинг', default=0.0)

    class Meta:
        verbose_name = 'Профиль рабочего'
        verbose_name_plural = 'Профили рабочих'
        ordering = ['-experience_points', '-rating']
        indexes = [
            models.Index(fields=['-experience_points'], name='workerprofile_xp_idx'),
        ]

    def __str__(self):
        return f'{self.user.display_name} — уровень {self.level} ({self.experience_points} XP)'

    def calculate_level(self):
        """Уровень растёт по квадратичной шкале, максимум — 50."""
        return min(50, int((self.experience_points / 50) ** 0.5) + 1)

    def add_xp(self, points, save=True):
        """Начислить опыт и синхронизировать уровень. Возвращает новый уровень."""
        self.experience_points += max(0, int(points))
        self.level = self.calculate_level()
        if save:
            self.save(update_fields=['experience_points', 'level'])
        return self.level

    @property
    def xp_for_next_level(self):
        """Порог XP, на котором открывается следующий уровень."""
        if self.level >= 50:
            return self.experience_points
        return 50 * (self.level ** 2)

    @property
    def xp_to_next_level(self):
        """Сколько XP осталось до следующего уровня."""
        if self.level >= 50:
            return 0
        required = 50 * (self.level ** 2)
        return max(0, required - self.experience_points)

    @property
    def level_progress_percent(self):
        if self.level >= 50:
            return 100
        current_floor = 50 * ((self.level - 1) ** 2)
        next_floor = 50 * (self.level ** 2)
        span = next_floor - current_floor
        if span <= 0:
            return 0
        return round((self.experience_points - current_floor) / span * 100)

    @property
    def on_time_rate(self):
        if not self.completed_tasks:
            return 0
        return round(self.on_time_tasks / self.completed_tasks * 100)


class XPLog(models.Model):
    """Журнал начисления и списания опыта."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name='Пользователь',
        related_name='xp_logs', on_delete=models.CASCADE,
    )
    amount = models.IntegerField('Сумма XP')
    reason = models.CharField('Причина', max_length=255)
    created_at = models.DateTimeField('Когда', auto_now_add=True)

    class Meta:
        verbose_name = 'Запись опыта'
        verbose_name_plural = 'Журнал опыта'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['user', '-created_at'], name='xplog_user_date_idx'),
        ]

    def __str__(self):
        sign = '+' if self.amount > 0 else ''
        return f'{sign}{self.amount} XP — {self.reason}'


class BadgeAward(models.Model):
    """Факт получения достижения: нужен, чтобы показать дату."""

    profile = models.ForeignKey(
        WorkerProfile, verbose_name='Профиль', related_name='awards', on_delete=models.CASCADE,
    )
    badge = models.ForeignKey(
        Badge, verbose_name='Достижение', related_name='awards', on_delete=models.CASCADE,
    )
    awarded_at = models.DateTimeField('Получено', auto_now_add=True)

    class Meta:
        verbose_name = 'Выданное достижение'
        verbose_name_plural = 'Выданные достижения'
        unique_together = ('profile', 'badge')
        ordering = ['-awarded_at']

    def __str__(self):
        return f'{self.profile} — {self.badge}'


class Commendation(models.Model):
    """Ручное поощрение прораба. Опыт при этом пишется в общий журнал XP."""

    worker = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name='Рабочий',
        related_name='commendations', on_delete=models.CASCADE,
    )
    given_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name='Кто поощрил',
        related_name='given_commendations', on_delete=models.SET_NULL,
        null=True, blank=True,
    )
    title = models.CharField('За что', max_length=120)
    xp = models.PositiveIntegerField('Опыт')
    created_at = models.DateTimeField('Когда', auto_now_add=True)

    class Meta:
        verbose_name = 'Поощрение'
        verbose_name_plural = 'Поощрения'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['worker', '-created_at'], name='commendation_worker_date_idx'),
        ]

    def __str__(self):
        return f'{self.worker} — {self.title} (+{self.xp} XP)'