from django.contrib import admin
from django.utils.html import format_html

from .models import DailyCheckIn


@admin.register(DailyCheckIn)
class DailyCheckInAdmin(admin.ModelAdmin):
    list_display = (
        'worker', 'project', 'check_in_time', 'check_out_time',
        'duration', 'check_in_code', 'is_valid', 'is_confirmed_by_foreman',
    )
    list_filter = ('is_valid', 'is_confirmed_by_foreman', 'project', 'check_in_time')
    search_fields = (
        'worker__username', 'worker__last_name', 'project__name', 'check_in_code', 'notes',
    )
    autocomplete_fields = ('worker', 'project')
    list_select_related = ('worker', 'project')
    date_hierarchy = 'check_in_time'
    readonly_fields = ('created_at', 'duration', 'map_link')
    actions = ('confirm_by_foreman', 'invalidate_checkins')

    fieldsets = (
        ('Отметка', {'fields': ('worker', 'project', 'check_in_code')}),
        ('Время', {'fields': ('check_in_time', 'check_out_time', 'duration')}),
        ('Геолокация', {'fields': ('location_lat', 'location_lng', 'map_link')}),
        ('Проверка', {'fields': ('is_valid', 'is_confirmed_by_foreman', 'notes')}),
        ('Служебное', {'fields': ('created_at',)}),
    )

    @admin.display(description='Отработано, ч')
    def duration(self, obj):
        hours = obj.duration_hours
        if hours is None:
            return format_html('<span style="color:#f59e0b;">на объекте</span>')
        return f'{hours:.2f}'

    @admin.display(description='Карта')
    def map_link(self, obj):
        return format_html(
            '<a href="https://www.openstreetmap.org/?mlat={}&mlon={}#map=18/{}/{}" '
            'target="_blank">Показать точку на карте</a>',
            obj.location_lat, obj.location_lng, obj.location_lat, obj.location_lng,
        )

    @admin.action(description='Подтвердить выбранные отметки (прораб)')
    def confirm_by_foreman(self, request, queryset):
        updated = queryset.update(is_confirmed_by_foreman=True)
        self.message_user(request, f'Подтверждено отметок: {updated}.')

    @admin.action(description='Признать выбранные отметки некорректными')
    def invalidate_checkins(self, request, queryset):
        updated = queryset.update(is_valid=False)
        self.message_user(request, f'Помечено некорректными: {updated}.')