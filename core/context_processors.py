"""Контекстные процессоры шаблонов «СтройКонтроль»."""
from django.conf import settings


def asset_version(request):
    """Метка времени custom.css, чтобы браузер не держал старый файл."""
    path = settings.BASE_DIR / 'static' / 'css' / 'custom.css'
    try:
        version = int(path.stat().st_mtime)
    except OSError:
        version = 1
    return {'asset_version': version}


def notifications(request):
    """Добавляет счётчик и список непрочитанных уведомлений."""
    context = {
        'unread_notifications_count': 0,
        'recent_notifications': [],
    }

    user = getattr(request, 'user', None)
    if user is None or not user.is_authenticated:
        return context

    from projects.models import Notification

    qs = Notification.objects.filter(user=user).order_by('-created_at')
    context['unread_notifications_count'] = qs.filter(is_read=False).count()
    context['recent_notifications'] = list(qs[:10])
    return context
