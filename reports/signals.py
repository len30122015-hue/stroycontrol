"""Начисление опыта за сданный отчёт."""
from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import DailyReport


def grant_report_rewards(report):
    """Один раз: XP за отчёт, доп. XP за фото и счётчик сданных отчётов."""
    if getattr(report, '_rewards_granted', False) or not report.reported_by_id:
        return
    report._rewards_granted = True
    from gamification.utils import add_xp

    user = report.reported_by
    add_xp(user, 5, 'Отчёт сдан')
    if report.photos.exists():
        add_xp(user, 3, 'Фото к отчёту')
    profile = getattr(user, 'worker_profile', None)
    if profile is None:
        return
    profile.reports_submitted += 1
    profile.save(update_fields=['reports_submitted'])


@receiver(post_save, sender=DailyReport, dispatch_uid='daily_report_xp')
def award_report_xp(sender, instance, created, **kwargs):
    # Форма сначала сохраняет отчёт, затем фото, и сама вызывает награду.
    if created and not getattr(instance, '_defer_reward', False):
        grant_report_rewards(instance)
