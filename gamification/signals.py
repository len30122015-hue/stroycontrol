"""Автосоздание игрового профиля для пользователей с ролью «Рабочий»."""
from django.conf import settings
from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import WorkerProfile


@receiver(post_save, sender=settings.AUTH_USER_MODEL, dispatch_uid='create_worker_profile')
def create_worker_profile(sender, instance, created, **kwargs):
    # Строка 'WORKER' используется вместо импорта User, чтобы избежать
    # циклических импортов на этапе загрузки приложений.
    if getattr(instance, 'role', None) == 'WORKER':
        WorkerProfile.objects.get_or_create(user=instance)