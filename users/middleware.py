"""Middleware проверки модерации подрядчиков."""
from django.contrib import messages
from django.shortcuts import redirect
from django.urls import Resolver404, resolve, reverse


class ModerationCheckMiddleware:
    """Непромодерированный подрядчик ограничен до профиля/выхода."""

    ALLOWED_NAMES = {
        'users:login',
        'users:logout',
        'users:register',
        'users:profile',
        'users:settings',
        'landing:home',
        'admin:login',
        'admin:logout',
    }

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, 'user', None)
        if (
            user is not None
            and user.is_authenticated
            and getattr(user, 'is_contractor', False)
            and not user.is_moderated
            and not user.is_superuser
        ):
            match = getattr(request, 'resolver_match', None)
            if match is None:
                try:
                    match = resolve(request.path_info)
                except Resolver404:
                    match = None
            view_name = match.view_name if match else ''
            if view_name and view_name not in self.ALLOWED_NAMES and not view_name.startswith('admin:'):
                messages.warning(
                    request,
                    'Аккаунт подрядчика ожидает модерации администрацией.',
                )
                return redirect(reverse('users:profile'))

        return self.get_response(request)
