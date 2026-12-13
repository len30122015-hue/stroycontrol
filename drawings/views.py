"""Список, просмотр, загрузка и отметки чертежей."""
from itertools import groupby

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied
from django.db.models import Avg, Count, Max
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views import View
from django.views.decorators.http import require_GET

from projects.mixins import accessible_projects, can_manage_project
from projects.models import Task

from .forms import DrawingForm, DrawingMarkForm, DrawingReviewForm
from .models import Drawing, DrawingMark, DrawingReview


def _project_or_403(user, project_pk):
    return get_object_or_404(accessible_projects(user), pk=project_pk)


def _drawing_or_403(user, pk):
    return get_object_or_404(
        Drawing.objects.select_related('project', 'uploaded_by'),
        pk=pk,
        project__in=accessible_projects(user),
    )


class DrawingHubView(LoginRequiredMixin, View):
    """Точка входа из меню: последний доступный объект или выбор."""

    def get(self, request):
        project = accessible_projects(request.user).order_by('-updated_at').first()
        if project is None:
            return render(request, 'drawings/drawing_pick.html', {'projects': []})
        if request.GET.get('pick'):
            return render(request, 'drawings/drawing_pick.html', {
                'projects': accessible_projects(request.user).order_by('name'),
            })
        return redirect('drawings:list', project_pk=project.pk)


class DrawingListView(LoginRequiredMixin, View):
    template_name = 'drawings/drawing_list.html'

    def get(self, request, project_pk):
        project = _project_or_403(request.user, project_pk)
        drawings = list(
            project.drawings.select_related('uploaded_by').order_by('floor', 'section', 'title', '-version')
        )
        groups = []
        for key, items in groupby(drawings, key=lambda item: (item.floor or '—', item.get_section_display() or '—')):
            groups.append({'floor': key[0], 'section': key[1], 'items': list(items)})
        return render(request, self.template_name, {
            'project': project,
            'groups': groups,
            'can_upload': can_manage_project(request.user, project),
            'is_admin': request.user.role == 'ADMIN' or request.user.is_superuser,
        })


class DrawingUploadView(LoginRequiredMixin, View):
    template_name = 'drawings/drawing_upload.html'

    def dispatch(self, request, *args, **kwargs):
        self.project = _project_or_403(request.user, kwargs['project_pk'])
        if not can_manage_project(request.user, self.project):
            raise PermissionDenied('Загружать чертежи могут администратор и подрядчик объекта.')
        return super().dispatch(request, *args, **kwargs)

    def get(self, request, *args, **kwargs):
        return render(request, self.template_name, {
            'project': self.project,
            'form': DrawingForm(),
        })

    def post(self, request, *args, **kwargs):
        form = DrawingForm(request.POST, request.FILES)
        if not form.is_valid():
            return render(request, self.template_name, {'project': self.project, 'form': form})
        drawing = form.save(commit=False)
        drawing.project = self.project
        drawing.uploaded_by = request.user
        drawing.status = Drawing.Status.CURRENT
        current_max = Drawing.objects.filter(
            project=self.project,
            title=drawing.title,
            floor=drawing.floor,
            section=drawing.section,
        ).aggregate(max_version=Max('version'))['max_version'] or 0
        drawing.version = current_max + 1
        drawing.save()
        messages.success(request, f'Чертёж загружен, версия {drawing.version}.')
        return redirect('drawings:list', project_pk=self.project.pk)


class DrawingDetailView(LoginRequiredMixin, View):
    template_name = 'drawings/drawing_detail.html'

    def get(self, request, pk):
        drawing = _drawing_or_403(request.user, pk)
        versions = Drawing.objects.filter(
            project=drawing.project,
            title=drawing.title,
            floor=drawing.floor,
            section=drawing.section,
        ).order_by('-version')
        stats = drawing.reviews.aggregate(
            avg_quality=Avg('quality_rating'),
            avg_clarity=Avg('clarity_rating'),
            avg_rating=Avg('rating'),
            count=Count('id'),
        )
        quality = stats['avg_quality']
        clarity = stats['avg_clarity']
        if quality is not None and clarity is not None:
            average = (quality + clarity) / 2
        else:
            average = stats['avg_rating']
        already = drawing.reviews.filter(reviewer=request.user).exists()
        return render(request, self.template_name, {
            'drawing': drawing,
            'versions': versions,
            'average': average,
            'review_count': stats['count'],
            'mark_form': DrawingMarkForm(prefix='mark'),
            'review_form': DrawingReviewForm(prefix='review'),
            'already_reviewed': already,
            'can_mark': can_manage_project(request.user, drawing.project),
        })


class DrawingDeleteView(LoginRequiredMixin, View):
    def post(self, request, pk):
        drawing = _drawing_or_403(request.user, pk)
        if request.user.role != 'ADMIN' and not request.user.is_superuser:
            raise PermissionDenied('Удалять чертежи может только администратор.')
        project_id = drawing.project_id
        drawing.delete()
        messages.success(request, 'Чертёж удалён.')
        return redirect('drawings:list', project_pk=project_id)


class DrawingMarkCreateView(LoginRequiredMixin, View):
    def post(self, request, pk):
        drawing = _drawing_or_403(request.user, pk)
        if not can_manage_project(request.user, drawing.project):
            raise PermissionDenied('Ставить отметки могут администратор и подрядчик.')
        form = DrawingMarkForm(request.POST, prefix='mark')
        if not form.is_valid():
            messages.error(request, 'Не удалось сохранить отметку.')
            return redirect('drawings:detail', pk=drawing.pk)
        task = None
        if form.cleaned_data['create_task']:
            task = Task.objects.create(
                project=drawing.project,
                title=form.cleaned_data['title'],
                description=form.cleaned_data.get('comment') or '',
                task_type=form.cleaned_data['mark_type'],
                priority=form.cleaned_data.get('priority') or Task.Priority.MEDIUM,
                assigned_to=form.cleaned_data.get('assigned_to'),
                due_date=form.cleaned_data.get('due_date'),
                created_by=request.user,
            )
        DrawingMark.objects.create(
            drawing=drawing,
            x_position=form.cleaned_data['x_position'],
            y_position=form.cleaned_data['y_position'],
            mark_type=form.cleaned_data['mark_type'],
            comment=form.cleaned_data.get('comment') or '',
            task=task,
            created_by=request.user,
        )
        messages.success(request, 'Отметка поставлена.')
        return redirect('drawings:detail', pk=drawing.pk)


class DrawingReviewCreateView(LoginRequiredMixin, View):
    def post(self, request, pk):
        drawing = _drawing_or_403(request.user, pk)
        if drawing.reviews.filter(reviewer=request.user).exists():
            messages.error(request, 'Вы уже оценивали этот чертёж.')
            return redirect('drawings:detail', pk=drawing.pk)
        form = DrawingReviewForm(request.POST, prefix='review')
        if not form.is_valid():
            messages.error(request, 'Укажите обе оценки от 1 до 5.')
            return redirect('drawings:detail', pk=drawing.pk)
        quality = form.cleaned_data['quality_rating']
        clarity = form.cleaned_data['clarity_rating']
        DrawingReview.objects.create(
            drawing=drawing,
            reviewer=request.user,
            rating=round((quality + clarity) / 2),
            quality_rating=quality,
            clarity_rating=clarity,
            comment=form.cleaned_data.get('comment') or '',
            has_issues=form.cleaned_data.get('has_issues') or False,
        )
        messages.success(request, 'Оценка сохранена.')
        return redirect('drawings:detail', pk=drawing.pk)


@require_GET
def drawing_marks_api(request, pk):
    if not request.user.is_authenticated:
        return JsonResponse({'error': 'Требуется авторизация'}, status=401)
    drawing = _drawing_or_403(request.user, pk)
    marks = []
    for mark in drawing.marks.select_related('task'):
        marks.append({
            'id': mark.id,
            'x_position': mark.x_position,
            'y_position': mark.y_position,
            'mark_type': mark.mark_type,
            'mark_type_display': mark.get_mark_type_display(),
            'comment': mark.comment,
            'task_title': mark.task.title if mark.task_id else '',
            'created_at': mark.created_at.isoformat(),
        })
    return JsonResponse({'marks': marks, 'file_url': drawing.file.url, 'is_pdf': drawing.is_pdf})
