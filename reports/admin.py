from django.contrib import admin
from django.utils.html import format_html

from .models import DailyReport, Photo, Timesheet, WorkRecord


@admin.register(Photo)
class PhotoAdmin(admin.ModelAdmin):
    list_display = ('preview', 'caption', 'uploaded_by', 'uploaded_at', 'latitude', 'longitude')
    list_display_links = ('preview', 'caption')
    list_filter = ('uploaded_at',)
    search_fields = ('caption', 'uploaded_by__username', 'uploaded_by__last_name')
    autocomplete_fields = ('uploaded_by',)
    list_select_related = ('uploaded_by',)
    date_hierarchy = 'uploaded_at'
    readonly_fields = ('uploaded_at', 'preview_large')

    fieldsets = (
        ('Файл', {'fields': ('file', 'preview_large', 'caption')}),
        ('Геолокация', {'fields': ('latitude', 'longitude')}),
        ('Служебное', {'fields': ('uploaded_by', 'uploaded_at')}),
    )

    @admin.display(description='Превью')
    def preview(self, obj):
        if obj.file:
            return format_html(
                '<img src="{}" style="height:50px;width:70px;object-fit:cover;border-radius:4px;" />',
                obj.file.url,
            )
        return '—'

    @admin.display(description='Предпросмотр')
    def preview_large(self, obj):
        if obj.file:
            return format_html(
                '<img src="{}" style="max-height:320px;border-radius:8px;" />', obj.file.url,
            )
        return 'Файл не загружен'


@admin.register(DailyReport)
class DailyReportAdmin(admin.ModelAdmin):
    list_display = (
        'report_date', 'project', 'reported_by', 'workers_count',
        'weather', 'photos_count', 'created_at',
    )
    list_filter = ('report_date', 'project', 'created_at')
    search_fields = (
        'project__name', 'completed_works', 'problems',
        'materials_used', 'reported_by__username',
    )
    autocomplete_fields = ('project', 'reported_by')
    filter_horizontal = ('photos',)
    list_select_related = ('project', 'reported_by')
    date_hierarchy = 'report_date'
    readonly_fields = ('created_at',)

    fieldsets = (
        ('Общее', {'fields': ('project', 'report_date', 'reported_by', 'weather', 'workers_count')}),
        ('Содержание', {
            'fields': ('completed_works', 'materials_used', 'problems', 'plans_tomorrow'),
        }),
        ('Фотоматериалы', {'fields': ('photos',)}),
        ('Служебное', {'fields': ('created_at',)}),
    )

    @admin.display(description='Фото')
    def photos_count(self, obj):
        return obj.photos.count()


@admin.register(WorkRecord)
class WorkRecordAdmin(admin.ModelAdmin):
    list_display = (
        'date', 'worker', 'project', 'work_type', 'hours_worked',
        'volume_display', 'quality_rating', 'approved_by',
    )
    list_filter = ('date', 'project', 'quality_rating', 'work_type')
    search_fields = (
        'worker__username', 'worker__last_name', 'work_type', 'project__name',
    )
    autocomplete_fields = ('worker', 'project', 'task', 'approved_by')
    list_select_related = ('worker', 'project', 'approved_by')
    date_hierarchy = 'date'
    readonly_fields = ('created_at',)
    actions = ('approve_records',)

    @admin.display(description='Объём')
    def volume_display(self, obj):
        return f'{obj.volume_completed:g} {obj.unit}'.strip()

    @admin.action(description='Подтвердить выбранную выработку')
    def approve_records(self, request, queryset):
        updated = queryset.update(approved_by=request.user)
        self.message_user(request, f'Подтверждено записей: {updated}.')


@admin.register(Timesheet)
class TimesheetAdmin(admin.ModelAdmin):
    list_display = (
        'worker', 'period', 'total_hours', 'total_days',
        'overtime_hours', 'status', 'approved_by',
    )
    list_filter = ('status', 'year', 'month')
    search_fields = ('worker__username', 'worker__last_name', 'worker__company')
    autocomplete_fields = ('worker', 'approved_by')
    list_select_related = ('worker', 'approved_by')
    actions = ('approve_timesheets', 'reject_timesheets')

    @admin.display(description='Период')
    def period(self, obj):
        return f'{obj.month_name} {obj.year}'

    @admin.action(description='Утвердить выбранные табели')
    def approve_timesheets(self, request, queryset):
        updated = queryset.update(status=Timesheet.Status.APPROVED, approved_by=request.user)
        self.message_user(request, f'Утверждено табелей: {updated}.')

    @admin.action(description='Отклонить выбранные табели')
    def reject_timesheets(self, request, queryset):
        updated = queryset.update(status=Timesheet.Status.REJECTED, approved_by=request.user)
        self.message_user(request, f'Отклонено табелей: {updated}.')