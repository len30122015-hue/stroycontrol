"""Начисление опыта и проверка достижений."""
from django.db import transaction

from projects.models import Notification

from .models import Badge, BadgeAward, Commendation, WorkerProfile, XPLog

LEVEL_TITLES = (
    (1, 10, 'Новичок'),
    (11, 20, 'Опытный строитель'),
    (21, 30, 'Мастер'),
    (31, 40, 'Ветеран'),
    (41, 50, 'Легенда стройки'),
)

DEFAULT_BADGES = (
    {
        'name': 'Первый отчёт',
        'description': 'Сдать первый ежедневный отчёт.',
        'icon': Badge.Icon.TROPHY,
        'requirement': 'Сдано отчётов не меньше 1',
        'xp_reward': 20,
        'code': 'first_report',
    },
    {
        'name': 'Неделя без пропусков',
        'description': 'Работать на объекте семь дней подряд.',
        'icon': Badge.Icon.FLAME,
        'requirement': 'Серия дней не меньше 7',
        'xp_reward': 50,
        'code': 'streak_week',
    },
    {
        'name': 'Скорострел',
        'description': 'Закрыть десять задач.',
        'icon': Badge.Icon.BOLT,
        'requirement': 'Выполнено задач не меньше 10',
        'xp_reward': 40,
        'code': 'fast',
    },
    {
        'name': 'Снайпер',
        'description': 'Закрывать задачи в срок.',
        'icon': Badge.Icon.TARGET,
        'requirement': 'Не меньше 20 задач в срок и доля в срок от 90%',
        'xp_reward': 80,
        'code': 'sniper',
    },
    {
        'name': 'Фотограф',
        'description': 'Загрузить пятьдесят фотографий с объекта.',
        'icon': Badge.Icon.STAR,
        'requirement': 'Загружено фото не меньше 50',
        'xp_reward': 60,
        'code': 'photographer',
    },
    {
        'name': 'Легенда стройки',
        'description': 'Достичь максимального уровня.',
        'icon': Badge.Icon.MEDAL,
        'requirement': 'Уровень не ниже 50',
        'xp_reward': 200,
        'code': 'legend',
    },
)


def level_title(level):
    for start, end, title in LEVEL_TITLES:
        if start <= level <= end:
            return title
    return LEVEL_TITLES[-1][2]


def add_xp(user, amount, reason):
    """Найти или создать профиль, изменить XP и записать журнал.

    Отрицательный итог прижимается к нулю. При росте уровня создаётся уведомление.
    """
    amount = int(amount)
    with transaction.atomic():
        profile, _created = WorkerProfile.objects.select_for_update().get_or_create(user=user)
        old_level = profile.level
        profile.experience_points = max(0, profile.experience_points + amount)
        profile.level = profile.calculate_level()
        profile.save(update_fields=['experience_points', 'level'])
        XPLog.objects.create(user=user, amount=amount, reason=reason)
        if profile.level > old_level:
            Notification.objects.create(
                user=user,
                notification_type=Notification.NotificationType.LEVEL_UP,
                title=f'Новый уровень: {profile.level}',
                message=f'{level_title(profile.level)}. {reason}',
            )
    profile.refresh_from_db()
    return profile


def grant_commendation(foreman, worker, title, xp):
    """Поощрение прораба: запись и то же начисление XP, что у остальной системы."""
    with transaction.atomic():
        commendation = Commendation.objects.create(
            worker=worker, given_by=foreman, title=title, xp=xp,
        )
        add_xp(worker, xp, f'Поощрение: {title}')
        Notification.objects.create(
            user=worker,
            notification_type=Notification.NotificationType.REWARD,
            title='Поощрение',
            message=f'{foreman.display_name}: «{title}». +{xp} XP.',
        )
    return commendation


def ensure_default_badges():
    badges = {}
    for item in DEFAULT_BADGES:
        badge, _created = Badge.objects.get_or_create(
            name=item['name'],
            defaults={
                'description': item['description'],
                'icon': item['icon'],
                'requirement': item['requirement'],
                'xp_reward': item['xp_reward'],
            },
        )
        badges[item['code']] = badge
    return badges


def check_badges(user):
    """Выдать предопределённые достижения, условия которых уже выполнены."""
    from reports.models import Photo

    profile, _created = WorkerProfile.objects.get_or_create(user=user)
    badges = ensure_default_badges()
    owned = set(profile.badges.values_list('pk', flat=True))
    photo_count = Photo.objects.filter(uploaded_by=user).count()
    on_time_rate = (
        profile.on_time_tasks / profile.completed_tasks if profile.completed_tasks else 0
    )
    checks = {
        'first_report': profile.reports_submitted >= 1,
        'streak_week': profile.streak_days >= 7,
        'fast': profile.completed_tasks >= 10,
        'sniper': profile.on_time_tasks >= 20 and on_time_rate >= 0.9,
        'photographer': photo_count >= 50,
        'legend': profile.level >= 50,
    }
    awarded = []
    for code, badge in badges.items():
        if badge.pk in owned or not checks.get(code):
            continue
        profile.badges.add(badge)
        BadgeAward.objects.get_or_create(profile=profile, badge=badge)
        add_xp(user, badge.xp_reward, f'Достижение: {badge.name}')
        awarded.append(badge)
    return awarded
