from django.contrib import admin
from django.utils.html import format_html

from .models import Badge, Commendation, WorkerProfile


@admin.register(Badge)
class BadgeAdmin(admin.ModelAdmin):
    list_display = ('icon', 'name', 'xp_reward', 'short_description', 'workers_count')
    list_filter = ('xp_reward',)
    search_fields = ('name', 'description', 'requirement')
    list_per_page = 30

    @admin.display(description='Описание')
    def short_description(self, obj):
        return obj.description if len(obj.description) <= 70 else f'{obj.description[:70]}…'

    @admin.display(description='Выдано')
    def workers_count(self, obj):
        return obj.workers.count()


@admin.register(WorkerProfile)
class WorkerProfileAdmin(admin.ModelAdmin):
    list_display = (
        'user', 'level', 'experience_points', 'level_progress',
        'completed_tasks', 'on_time_tasks', 'reports_submitted',
        'defects_fixed', 'streak_days', 'rating',
    )
    list_filter = ('level', 'streak_days')
    search_fields = ('user__username', 'user__first_name', 'user__last_name', 'user__specialization')
    autocomplete_fields = ('user',)
    filter_horizontal = ('badges',)
    list_select_related = ('user',)
    readonly_fields = ('level_progress', 'xp_to_next_level')
    actions = ('recalculate_levels',)
    list_per_page = 30

    fieldsets = (
        ('Рабочий', {'fields': ('user',)}),
        ('Прогресс', {'fields': ('level', 'experience_points', 'level_progress', 'xp_to_next_level', 'rating')}),
        ('Статистика', {
            'fields': ('completed_tasks', 'on_time_tasks', 'reports_submitted', 'defects_fixed', 'streak_days'),
        }),
        ('Достижения', {'fields': ('badges',)}),
    )

    @admin.display(description='Прогресс уровня')
    def level_progress(self, obj):
        percent = obj.level_progress_percent
        return format_html(
            '<div style="background:#e5e7eb;width:120px;height:12px;border-radius:6px;">'
            '<div style="background:#16a34a;width:{}px;height:12px;border-radius:6px;"></div>'
            '</div><small>{}%</small>',
            int(percent * 1.2), percent,
        )

    @admin.display(description='XP до следующего уровня')
    def xp_to_next_level(self, obj):
        return obj.xp_to_next_level

    @admin.action(description='Пересчитать уровень по опыту')
    def recalculate_levels(self, request, queryset):
        updated = 0
        for profile in queryset:
            new_level = profile.calculate_level()
            if new_level != profile.level:
                profile.level = new_level
                profile.save(update_fields=['level'])
                updated += 1
        self.message_user(request, f'Обновлено уровней: {updated}.')


@admin.register(Commendation)
class CommendationAdmin(admin.ModelAdmin):
    list_display = ('created_at', 'worker', 'title', 'xp', 'given_by')
    list_filter = ('created_at',)
    search_fields = ('title', 'worker__username', 'worker__last_name', 'given_by__last_name')
    autocomplete_fields = ('worker', 'given_by')
    list_select_related = ('worker', 'given_by')
    readonly_fields = ('created_at',)