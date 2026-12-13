"""Middleware проекта: доступ к текущему пользователю из сигналов."""
from threading import local

_thread_locals = local()


def get_current_user():
    return getattr(_thread_locals, 'user', None)


class CurrentUserMiddleware:
    """Сохраняет request.user в thread-local для StatusHistory.changed_by."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        _thread_locals.user = getattr(request, 'user', None)
        try:
            return self.get_response(request)
        finally:
            _thread_locals.user = None
