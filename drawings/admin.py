from django.contrib import admin
from django.utils.html import format_html

from .models import Drawing, DrawingMark, DrawingReview


class DrawingMarkInline(admin.TabularInline):
    model = DrawingMark
    extra = 0
    fields = ('x_position', 'y_position', 'task', 'comment', 'created_by')
    autocomplete_fields = ('task', 'created_by')
    show_change_link = True


class DrawingReviewInline(admin.TabularInline):
    model = DrawingReview
    extra = 0
    fields = ('reviewer', 'rating', 'has_issues', 'comment')
    autocomplete_fields = ('reviewer',)
    show_change_link = True


@admin.register(Drawing)
class DrawingAdmin(admin.ModelAdmin):
    list_display = (
        'title', 'project', 'section', 'floor', 'version',
        'status', 'revision_date', 'uploaded_by', 'marks_count',
    )
    list_filter = ('status', 'section', 'revision_date')
    search_fields = ('title', 'project__name', 'floor', 'cancelled_reason')
    autocomplete_fields = ('project', 'uploaded_by')
    list_select_related = ('project', 'uploaded_by')
    date_hierarchy = 'revision_date'
    readonly_fields = ('revision_date', 'marks_count', 'file_link')
    inlines = (DrawingMarkInline, DrawingReviewInline)
    actions = ('archive_drawings', 'cancel_drawings')

    fieldsets = (
        ('Чертёж', {'fields': ('project', 'title', 'file', 'file_link', 'version')}),
        ('Привязка', {'fields': ('section', 'floor')}),
        ('Статус', {'fields': ('status', 'cancelled_at', 'cancelled_reason')}),
        ('Служебное', {'fields': ('uploaded_by', 'revision_date', 'marks_count')}),
    )

    @admin.display(description='Отметок')
    def marks_count(self, obj):
        return obj.marks.count()

    @admin.display(description='Ссылка на файл')
    def file_link(self, obj):
        if obj.file:
            return format_html('<a href="{}" target="_blank">Открыть чертёж</a>', obj.file.url)
        return 'Файл не загружен'

    @admin.action(description='Перевести выбранные чертежи в архив')
    def archive_drawings(self, request, queryset):
        updated = queryset.update(status=Drawing.Status.ARCHIVED)
        self.message_user(request, f'В архив переведено: {updated}.')

    @admin.action(description='Отменить выбранные чертежи')
    def cancel_drawings(self, request, queryset):
        from django.utils import timezone
        updated = queryset.update(
            status=Drawing.Status.CANCELLED,
            cancelled_at=timezone.now(),
            cancelled_reason='Отменён через админ-панель',
        )
        self.message_user(request, f'Отменено чертежей: {updated}.')


@admin.register(DrawingMark)
class DrawingMarkAdmin(admin.ModelAdmin):
    list_display = ('drawing', 'position', 'task', 'created_by', 'created_at')
    list_filter = ('created_at', 'drawing__section')
    search_fields = ('comment', 'drawing__title', 'created_by__username')
    autocomplete_fields = ('drawing', 'task', 'created_by')
    list_select_related = ('drawing', 'task', 'created_by')
    date_hierarchy = 'created_at'
    readonly_fields = ('created_at',)

    @admin.display(description='Координаты')
    def position(self, obj):
        return f'X: {obj.x_position:.1f}% / Y: {obj.y_position:.1f}%'


@admin.register(DrawingReview)
class DrawingReviewAdmin(admin.ModelAdmin):
    list_display = ('drawing', 'reviewer', 'rating', 'has_issues', 'created_at')
    list_filter = ('has_issues', 'rating', 'created_at')
    search_fields = ('comment', 'drawing__title', 'reviewer__username', 'reviewer__last_name')
    autocomplete_fields = ('drawing', 'reviewer')
    list_select_related = ('drawing', 'reviewer')
    date_hierarchy = 'created_at'
    readonly_fields = ('created_at',)