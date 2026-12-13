"""Новая актуальная версия чертежа аннулирует предыдущие с тем же шифром."""
from django.db.models.signals import post_save
from django.dispatch import receiver
from django.utils import timezone

from .models import Drawing


@receiver(post_save, sender=Drawing, dispatch_uid='drawing_cancel_previous')
def cancel_previous_versions(sender, instance, created, **kwargs):
    if not created or instance.status != Drawing.Status.CURRENT:
        return
    Drawing.objects.filter(
        project_id=instance.project_id,
        title=instance.title,
        floor=instance.floor,
        section=instance.section,
        status=Drawing.Status.CURRENT,
    ).exclude(pk=instance.pk).update(
        status=Drawing.Status.CANCELLED,
        cancelled_at=timezone.now(),
        cancelled_reason='Заменено новой версией',
    )
