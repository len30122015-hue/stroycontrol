from django.contrib import admin
from django.utils.html import format_html

from .models import Comment, Notification, Project, Stage, StatusHistory, Task


class StageInline(admin.TabularInline):
    model = Stage
    extra = 0
    show_change_link = True
    fields = (
        'order', 'name', 'status', 'planned_progress', 'actual_progress',
        'planned_start_date', 'planned_end_date',
    )
    ordering = ('order',)


@admin.register(Project)
class ProjectAdmin(admin.ModelAdmin):
    list_display = (
        'name', 'address', 'status_badge', 'customer', 'contractor',
        'planned_start_date', 'planned_end_date', 'progress_percent',
        'budget', 'spent_budget',
    )
    list_display_links = ('name',)
    list_filter = ('status', 'planned_start_date', 'planned_end_date', 'created_at')
    search_fields = ('name', 'address', 'description')
    autocomplete_fields = ('customer', 'contractor')
    list_select_related = ('customer', 'contractor')
    date_hierarchy = 'created_at'
    readonly_fields = ('created_at', 'updated_at', 'progress_percent', 'budget_spent_percent')
    inlines = (StageInline,)
    save_on_top = True
    list_per_page = 25

    fieldsets = (
        ('Объект', {'fields': ('name', 'address', 'description', 'status', 'before_photo')}),
        ('Координаты на карте', {'fields': ('latitude', 'longitude')}),
        ('Сроки', {'fields': ('planned_start_date', 'planned_end_date', 'actual_end_date')}),
        ('Финансы', {'fields': ('budget', 'spent_budget', 'budget_spent_percent')}),
        ('Участники', {'fields': ('customer', 'contractor')}),
        ('Служебное', {'fields': ('progress_percent', 'created_at', 'updated_at')}),
    )

    @admin.display(description='Прогресс, %')
    def progress_percent(self, obj):
        return f'{obj.progress_percent}%'

    @admin.display(description='Освоено бюджета, %')
    def budget_spent_percent(self, obj):
        return f'{obj.budget_spent_percent}%'

    @admin.display(description='Статус', ordering='status')
    def status_badge(self, obj):
        colors = {
            Project.Status.PLANNING: '#6b7280',
            Project.Status.IN_PROGRESS: '#2563eb',
            Project.Status.ON_HOLD: '#f59e0b',
            Project.Status.COMPLETED: '#16a34a',
            Project.Status.CANCELLED: '#dc2626',
        }
        return format_html(
            '<span style="color:#fff;background:{};padding:2px 8px;border-radius:10px;'
            'font-size:11px;white-space:nowrap;">{}</span>',
            colors.get(obj.status, '#6b7280'),
            obj.get_status_display(),
        )


@admin.register(Stage)
class StageAdmin(admin.ModelAdmin):
    list_display = (
        'name', 'project', 'order', 'status', 'planned_progress',
        'actual_progress', 'progress_delta', 'planned_start_date', 'planned_end_date',
    )
    list_filter = ('status', 'planned_start_date', 'planned_end_date')
    search_fields = ('name', 'description', 'project__name')
    autocomplete_fields = ('project',)
    list_select_related = ('project',)
    list_editable = ('order', 'actual_progress', 'status')
    ordering = ('project', 'order')

    @admin.display(description='Отклонение, п.п.')
    def progress_delta(self, obj):
        delta = obj.progress_delta
        color = '#16a34a' if delta >= 0 else '#dc2626'
        return format_html('<b style="color:{};">{:+d}</b>', color, delta)


@admin.register(Task)
class TaskAdmin(admin.ModelAdmin):
    list_display = (
        'title', 'project', 'stage', 'task_type', 'priority',
        'status', 'assigned_to', 'due_date', 'created_at',
    )
    list_filter = ('task_type', 'priority', 'status', 'created_at', 'due_date')
    search_fields = ('title', 'description', 'project__name')
    autocomplete_fields = ('project', 'stage', 'assigned_to', 'created_by')
    list_select_related = ('project', 'stage', 'assigned_to')
    date_hierarchy = 'created_at'
    readonly_fields = ('created_at', 'updated_at')
    list_per_page = 30
    actions = ('mark_resolved', 'mark_closed')

    fieldsets = (
        ('Задача', {'fields': ('title', 'description', 'task_type', 'priority', 'status')}),
        ('Привязка', {'fields': ('project', 'stage')}),
        ('Люди', {'fields': ('assigned_to', 'created_by')}),
        ('Сроки', {'fields': ('due_date', 'completed_at')}),
        ('Служебное', {'fields': ('created_at', 'updated_at')}),
    )

    @admin.action(description='Отметить выбранные задачи как решённые')
    def mark_resolved(self, request, queryset):
        from django.utils import timezone
        updated = queryset.update(status=Task.Status.RESOLVED, completed_at=timezone.now())
        self.message_user(request, f'Решено задач: {updated}.')

    @admin.action(description='Закрыть выбранные задачи')
    def mark_closed(self, request, queryset):
        updated = queryset.update(status=Task.Status.CLOSED)
        self.message_user(request, f'Закрыто задач: {updated}.')


@admin.register(StatusHistory)
class StatusHistoryAdmin(admin.ModelAdmin):
    list_display = ('changed_at', 'field_name', 'old_value', 'new_value', 'changed_by', 'target')
    list_filter = ('field_name', 'changed_at')
    search_fields = ('field_name', 'old_value', 'new_value', 'comment', 'changed_by__username')
    list_select_related = ('changed_by', 'project', 'task', 'stage')
    date_hierarchy = 'changed_at'
    readonly_fields = tuple(f.name for f in StatusHistory._meta.fields)

    @admin.display(description='Объект изменения')
    def target(self, obj):
        return obj.project or obj.task or obj.stage or '—'

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ('title', 'user', 'notification_type', 'is_read', 'related_project', 'created_at')
    list_filter = ('notification_type', 'is_read', 'created_at')
    search_fields = ('title', 'message', 'user__username', 'user__last_name')
    autocomplete_fields = ('user', 'related_project', 'related_task')
    list_select_related = ('user', 'related_project')
    date_hierarchy = 'created_at'
    actions = ('mark_as_read', 'mark_as_unread')

    @admin.action(description='Отметить как прочитанные')
    def mark_as_read(self, request, queryset):
        updated = queryset.update(is_read=True)
        self.message_user(request, f'Отмечено прочитанными: {updated}.')

    @admin.action(description='Отметить как непрочитанные')
    def mark_as_unread(self, request, queryset):
        updated = queryset.update(is_read=False)
        self.message_user(request, f'Отмечено непрочитанными: {updated}.')


@admin.register(Comment)
class CommentAdmin(admin.ModelAdmin):
    list_display = ('author', 'project', 'task', 'short_text', 'created_at')
    list_filter = ('created_at', 'updated_at')
    search_fields = ('text', 'author__username', 'author__last_name', 'project__name')
    autocomplete_fields = ('project', 'task', 'author')
    list_select_related = ('author', 'project', 'task')
    date_hierarchy = 'created_at'
    readonly_fields = ('created_at', 'updated_at')

    @admin.display(description='Текст')
    def short_text(self, obj):
        return obj.short_text