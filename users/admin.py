from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.utils.html import format_html

from .models import User


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    list_display = (
        'username', 'display_name', 'role', 'company', 'phone',
        'is_moderated', 'is_active', 'created_at',
    )
    list_display_links = ('username', 'display_name')
    list_filter = ('role', 'is_moderated', 'is_active', 'is_staff', 'is_superuser', 'created_at')
    search_fields = ('username', 'first_name', 'last_name', 'email', 'phone', 'company', 'specialization')
    ordering = ('-created_at',)
    list_per_page = 30
    list_select_related = ()
    readonly_fields = ('created_at', 'last_login', 'date_joined', 'avatar_preview')
    filter_horizontal = ('groups', 'user_permissions')
    actions = ('approve_moderation', 'revoke_moderation')
    save_on_top = True

    fieldsets = (
        (None, {'fields': ('username', 'password')}),
        ('Персональные данные', {
            'fields': ('first_name', 'last_name', 'email', 'phone', 'avatar', 'avatar_preview'),
        }),
        ('Роль и организация', {
            'fields': ('role', 'company', 'specialization', 'employer', 'invitation_code', 'is_moderated'),
        }),
        ('Права доступа', {
            'fields': ('is_active', 'is_staff', 'is_superuser', 'groups', 'user_permissions'),
        }),
        ('Важные даты', {'fields': ('last_login', 'date_joined', 'created_at')}),
    )

    add_fieldsets = (
        (None, {
            'classes': ('wide',),
            'fields': (
                'username', 'email', 'first_name', 'last_name', 'phone',
                'role', 'company', 'specialization', 'is_moderated',
                'password1', 'password2',
            ),
        }),
    )

    @admin.display(description='ФИО', ordering='last_name')
    def display_name(self, obj):
        return obj.get_full_name() or '—'

    @admin.display(description='Аватар')
    def avatar_preview(self, obj):
        if obj.avatar:
            return format_html(
                '<img src="{}" style="height:80px;width:80px;object-fit:cover;border-radius:50%;" />',
                obj.avatar.url,
            )
        return 'Аватар не загружен'

    @admin.action(description='Одобрить модерацию выбранных подрядчиков')
    def approve_moderation(self, request, queryset):
        updated = queryset.filter(role=User.Role.CONTRACTOR).update(is_moderated=True)
        self.message_user(request, f'Модерацию прошли: {updated} подрядчик(ов).')

    @admin.action(description='Отозвать модерацию у выбранных подрядчиков')
    def revoke_moderation(self, request, queryset):
        updated = queryset.filter(role=User.Role.CONTRACTOR).update(is_moderated=False)
        self.message_user(request, f'Модерация отозвана у {updated} подрядчик(ов).')