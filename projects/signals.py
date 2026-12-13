"""Опыт за закрытие задачи. Старое значение статуса читается до сохранения."""
from django.db.models.signals import post_save, pre_save
from django.dispatch import receiver
from django.utils import timezone

from projects.models import Task


@receiver(pre_save, sender=Task, dispatch_uid='task_remember_status')
def remember_task_status(sender, instance, **kwargs):
    if not instance.pk:
        instance._previous_status = None
        return
    instance._previous_status = (
        Task.objects.filter(pk=instance.pk).values_list('status', flat=True).first()
    )


@receiver(post_save, sender=Task, dispatch_uid='task_award_xp')
def award_task_xp(sender, instance, created, **kwargs):
    closed = {Task.Status.CLOSED, Task.Status.RESOLVED}
    previous = getattr(instance, '_previous_status', None)
    if instance.status not in closed or previous in closed or not instance.assigned_to_id:
        return
    from gamification.utils import add_xp

    user = instance.assigned_to
    profile = add_xp(user, 10, 'Задача выполнена')
    if instance.task_type == Task.TaskType.DEFECT:
        profile = add_xp(user, 5, 'Дефект исправлен')
    profile.refresh_from_db()
    profile.completed_tasks += 1
    today = timezone.localdate()
    if instance.due_date is None or instance.due_date >= today:
        profile.on_time_tasks += 1
    if instance.task_type == Task.TaskType.DEFECT:
        profile.defects_fixed += 1
    profile.save(update_fields=['completed_tasks', 'on_time_tasks', 'defects_fixed'])
