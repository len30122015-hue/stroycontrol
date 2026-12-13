from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models


class UserManager(BaseUserManager):
    """Менеджер кастомной модели пользователя с поддержкой ролей."""

    use_in_migrations = True

    def _create_user(self, username, email, password, **extra_fields):
        if not username:
            raise ValueError('Необходимо указать логин пользователя')

        email = self.normalize_email(email) if email else ''
        user = self.model(username=username, email=email, **extra_fields)
        user.set_password(password)
        user.full_clean(exclude=['password'])
        user.save(using=self._db)
        return user

    def create_user(self, username, email=None, password=None, **extra_fields):
        extra_fields.setdefault('is_staff', False)
        extra_fields.setdefault('is_superuser', False)
        extra_fields.setdefault('role', User.Role.WORKER)
        return self._create_user(username, email, password, **extra_fields)

    def create_superuser(self, username, email=None, password=None, **extra_fields):
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        extra_fields.setdefault('role', User.Role.ADMIN)
        extra_fields.setdefault('is_moderated', True)

        if extra_fields.get('is_staff') is not True:
            raise ValueError('Суперпользователь должен иметь is_staff=True.')
        if extra_fields.get('is_superuser') is not True:
            raise ValueError('Суперпользователь должен иметь is_superuser=True.')

        return self._create_user(username, email, password, **extra_fields)

    # --- Удобные выборки по ролям -------------------------------------------
    def admins(self):
        return self.filter(role=User.Role.ADMIN)

    def contractors(self):
        return self.filter(role=User.Role.CONTRACTOR)

    def workers(self):
        return self.filter(role=User.Role.WORKER)

    def pending_moderation(self):
        return self.filter(role=User.Role.CONTRACTOR, is_moderated=False)


class User(AbstractUser):
    """Пользователь системы: администрация города, подрядчик или рабочий.

    Жители (гости) — анонимные посетители, отдельная роль им не нужна.
    """

    class Role(models.TextChoices):
        ADMIN = 'ADMIN', 'Администрация города'
        CONTRACTOR = 'CONTRACTOR', 'Подрядчик (прораб)'
        WORKER = 'WORKER', 'Рабочий'

    role = models.CharField(
        'Роль', max_length=20, choices=Role.choices, default=Role.WORKER, db_index=True,
    )
    phone = models.CharField('Телефон', max_length=20, blank=True)
    avatar = models.ImageField(
        'Аватар', upload_to='avatars/%Y/%m/', blank=True, null=True,
    )
    company = models.CharField(
        'Организация подрядчика', max_length=255, blank=True,
        help_text='Заполняется для подрядчиков',
    )
    specialization = models.CharField(
        'Специализация', max_length=100, blank=True,
        help_text='Например: каменщик, сварщик, электромонтажник',
    )
    invitation_code = models.CharField(
        'Код приглашения', max_length=32, blank=True, db_index=True,
        help_text='Код, по которому пользователь зарегистрировался в системе',
    )
    is_moderated = models.BooleanField(
        'Прошёл модерацию', default=False,
        help_text='Для подрядчиков: подтверждён администрацией города',
    )
    employer = models.ForeignKey(
        'self', verbose_name='Прораб', related_name='crew',
        on_delete=models.SET_NULL, null=True, blank=True,
        limit_choices_to={'role': 'CONTRACTOR'},
        help_text='Подрядчик, в чью команду входит рабочий',
    )
    created_at = models.DateTimeField('Дата регистрации', auto_now_add=True)

    objects = UserManager()

    class Meta:
        verbose_name = 'Пользователь'
        verbose_name_plural = 'Пользователи'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['role', 'is_moderated'], name='user_role_moderated_idx'),
        ]

    def __str__(self):
        return f'{self.get_full_name() or self.username} ({self.get_role_display()})'

    # --- Ролевые проверки ----------------------------------------------------
    @property
    def is_city_admin(self):
        return self.role == self.Role.ADMIN

    @property
    def is_contractor(self):
        return self.role == self.Role.CONTRACTOR

    @property
    def is_worker(self):
        return self.role == self.Role.WORKER

    @property
    def display_name(self):
        return self.get_full_name() or self.username

    @property
    def can_manage_projects(self):
        """Управлять проектами могут администрация и модерированные подрядчики."""
        if self.is_superuser:
            return True
        if self.is_city_admin:
            return True
        return self.is_contractor and self.is_moderated