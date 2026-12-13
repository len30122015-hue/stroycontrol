"""Подписка гостя на уведомления по объекту."""
from django.db import models


class ProjectSubscription(models.Model):
    project = models.ForeignKey(
        'projects.Project',
        verbose_name='Проект',
        related_name='subscriptions',
        on_delete=models.CASCADE,
    )
    email = models.EmailField('Email')
    created_at = models.DateTimeField('Создана', auto_now_add=True)

    class Meta:
        verbose_name = 'Подписка на проект'
        verbose_name_plural = 'Подписки на проекты'
        ordering = ['-created_at']
        constraints = [
            models.UniqueConstraint(
                fields=['project', 'email'],
                name='project_subscription_unique_email',
            ),
        ]

    def __str__(self):
        return f'{self.email} → проект #{self.project_id}'
