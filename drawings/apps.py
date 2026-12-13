from django.apps import AppConfig


class DrawingsConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'drawings'
    verbose_name = 'Чертежи и отметки'

    def ready(self):
        from . import signals  # noqa: F401