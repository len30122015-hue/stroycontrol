"""Views ядра: лендинг.

Рабочее представление гостевой страницы — landing.views.HomeView.
Класс ниже оставлен, чтобы старый импорт не сломался.
"""
from landing.views import HomeView


class LandingView(HomeView):
    """Прежнее имя. Редирект авторизованных пользователей живёт в HomeView."""
