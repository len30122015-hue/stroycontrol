"""JSON-эндпоинты без DRF."""
import json

from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.views.decorators.http import require_GET, require_POST

from .mixins import accessible_projects, can_create_report, can_see_budget
from .models import Project, Stage, StatusHistory, Task
from .subscriptions import ProjectSubscription


def _latest_report_photo(project):
    """Последнее фото самого свежего отчёта, у которого есть снимки."""
    reports = list(project.reports.all())
    reports.sort(key=lambda report: (report.report_date, report.created_at), reverse=True)
    for report in reports:
        photos = [photo for photo in report.photos.all() if photo.file]
        if not photos:
            continue
        photos.sort(key=lambda photo: photo.uploaded_at, reverse=True)
        return photos[0]
    return None


def _media_url(file_field):
    if not file_field:
        return ''
    try:
        return file_field.url
    except ValueError:
        return ''


def _iso(value):
    if value is None:
        return None
    if hasattr(value, 'isoformat'):
        return value.isoformat()
    return str(value)


def _person(user):
    if not user:
        return ''
    return user.display_name


def _history_target(entry):
    if entry.task_id:
        return f'Задача: {entry.task.title}'
    if entry.stage_id:
        return f'Этап: {entry.stage.name}'
    if entry.project_id:
        return entry.project.name
    return '—'


def _serialize_history(entry):
    return {
        'id': entry.id,
        'created_at': _iso(entry.changed_at),
        'target': _history_target(entry),
        'field_name': entry.field_name,
        'old_value': entry.old_value,
        'new_value': entry.new_value,
        'changed_by': _person(entry.changed_by),
        'comment': entry.comment,
    }


@require_GET
def project_detail_api(request, pk):
    """Данные проекта для slide-over панели. Права проверяются внутри."""
    if not request.user.is_authenticated:
        return JsonResponse({'error': 'Требуется авторизация'}, status=401)

    project = get_object_or_404(
        accessible_projects(request.user).select_related('contractor'),
        pk=pk,
    )
    stages = list(project.stages.all())
    progress_values = [stage.actual_progress for stage in stages]
    progress = round(sum(progress_values) / len(progress_values)) if progress_values else 0

    tasks = (
        project.tasks.select_related('assigned_to', 'stage')
        .order_by('stage__order', 'due_date', '-priority', '-created_at')[:40]
    )
    reports = (
        project.reports.select_related('reported_by')
        .prefetch_related('photos')
        .order_by('-report_date', '-created_at')[:3]
    )
    history = (
        StatusHistory.objects.filter(
            Q(project=project) | Q(stage__project=project) | Q(task__project=project)
        )
        .distinct()
        .select_related('changed_by', 'task', 'stage', 'project')
        .order_by('-changed_at')[:3]
    )

    payload = {
        'id': project.id,
        'name': project.name,
        'address': project.address,
        'status': project.status,
        'status_display': project.get_status_display(),
        'planned_start_date': _iso(project.planned_start_date),
        'planned_end_date': _iso(project.planned_end_date),
        'actual_end_date': _iso(project.actual_end_date),
        'contractor_name': _person(project.contractor),
        'contractor_id': project.contractor_id,
        'progress': progress,
        'can_create_report': can_create_report(request.user),
        'detail_url': f'/projects/{project.id}/',
        'report_url': f'/reports/create/?project_id={project.id}',
        'stages': [
            {
                'id': stage.id,
                'name': stage.name,
                'order': stage.order,
                'status': stage.status,
                'status_display': stage.get_status_display(),
                'planned_progress': stage.planned_progress,
                'actual_progress': stage.actual_progress,
                'is_overdue': stage.is_overdue,
                'planned_start_date': _iso(stage.planned_start_date),
                'planned_end_date': _iso(stage.planned_end_date),
            }
            for stage in stages
        ],
        'tasks': [
            {
                'id': task.id,
                'title': task.title,
                'priority': task.priority,
                'priority_display': task.get_priority_display(),
                'status': task.status,
                'status_display': task.get_status_display(),
                'assignee': _person(task.assigned_to),
                'due_date': _iso(task.due_date),
                'stage_id': task.stage_id,
                'is_overdue': task.is_overdue,
            }
            for task in tasks
        ],
        'reports': [
            {
                'id': report.id,
                'report_date': _iso(report.report_date),
                'author': _person(report.reported_by),
                'photos_count': len(report.photos.all()),
                'completed_works': report.completed_works[:180],
            }
            for report in reports
        ],
        'history': [_serialize_history(entry) for entry in history],
    }
    if can_see_budget(request.user, project):
        payload['budget'] = str(project.budget)
        payload['spent_budget'] = str(project.spent_budget)
    return JsonResponse(payload)


def _current_stage_name(project):
    stages = list(project.stages.all())
    for stage in stages:
        if stage.status == Stage.Status.IN_PROGRESS:
            return stage.name
    for stage in stages:
        if stage.status not in (Stage.Status.COMPLETED,):
            return stage.name
    if stages:
        return stages[-1].name
    return ''


@require_GET
def public_projects_api(request):
    """Публичные поля проектов, кроме отменённых. Без бюджета и заказчика."""
    projects = (
        Project.objects.exclude(status=Project.Status.CANCELLED)
        .prefetch_related('stages', 'reports__photos')
        .order_by('name')
    )
    data = []
    for project in projects:
        now_photo = _latest_report_photo(project)
        data.append({
            'id': project.id,
            'name': project.name,
            'address': project.address,
            'latitude': project.latitude,
            'longitude': project.longitude,
            'status': project.status,
            'status_display': project.get_status_display(),
            'planned_end_date': _iso(project.planned_end_date),
            'current_stage': _current_stage_name(project),
            'before_url': _media_url(project.before_photo),
            'now_url': _media_url(now_photo.file) if now_photo else '',
        })
    return JsonResponse(data, safe=False)


@require_POST
def public_subscribe(request):
    """Создаёт ProjectSubscription по email и id проекта."""
    if request.content_type and 'application/json' in request.content_type:
        try:
            body = json.loads(request.body.decode() or '{}')
        except json.JSONDecodeError:
            body = {}
        email = (body.get('email') or '').strip()
        project_id = body.get('project_id') or body.get('project')
    else:
        email = (request.POST.get('email') or '').strip()
        project_id = request.POST.get('project_id') or request.POST.get('project')

    try:
        validate_email(email)
    except ValidationError:
        return JsonResponse({'ok': False, 'error': 'Укажите корректный email'}, status=400)

    project = get_object_or_404(
        Project.objects.exclude(status=Project.Status.CANCELLED),
        pk=project_id,
    )
    subscription, created = ProjectSubscription.objects.get_or_create(
        project=project,
        email=email.lower(),
    )
    return JsonResponse({
        'ok': True,
        'created': created,
        'id': subscription.id,
        'message': 'Подписка оформлена' if created else 'Вы уже подписаны на этот объект',
    })
