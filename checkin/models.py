from django.conf import settings
from django.db import models

from projects.models import Project


class DailyCheckIn(models.Model):
    """Отметка рабочего о приходе на объект и уходе с него."""

    worker = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name='Рабочий',
        related_name='checkins', on_delete=models.CASCADE,
        limit_choices_to={'role': 'WORKER'},
    )
    project = models.ForeignKey(
        Project, verbose_name='Объект', related_name='checkins', on_delete=models.CASCADE,
    )
    check_in_time = models.DateTimeField('Время прихода')
    check_out_time = models.DateTimeField('Время ухода', null=True, blank=True)
    check_in_code = models.CharField(
        'Код объекта', max_length=6,
        help_text='Код, который прораб показывает на объекте',
    )
    location_lat = models.FloatField('Широта отметки')
    location_lng = models.FloatField('Долгота отметки')
    is_valid = models.BooleanField('Отметка корректна', default=True)
    is_confirmed_by_foreman = models.BooleanField('Подтверждено прорабом', default=False)
    notes = models.TextField('Примечания', blank=True)
    created_at = models.DateTimeField('Создана', auto_now_add=True)

    class Meta:
        verbose_name = 'Отметка о приходе'
        verbose_name_plural = 'Отметки о приходе'
        ordering = ['-check_in_time']
        indexes = [
            models.Index(fields=['worker', 'check_in_time'], name='checkin_worker_time_idx'),
            models.Index(fields=['project', 'check_in_time'], name='checkin_project_time_idx'),
        ]

    def __str__(self):
        return (
            f'{self.worker.display_name} — {self.project.name} '
            f'({self.check_in_time:%d.%m.%Y %H:%M})'
        )

    @property
    def is_open(self):
        return self.check_out_time is None

    @property
    def duration_hours(self):
        """Отработанные часы по отметке (None, если уход не отмечен)."""
        if not self.check_out_time:
            return None
        delta = self.check_out_time - self.check_in_time
        return round(delta.total_seconds() / 3600, 2)