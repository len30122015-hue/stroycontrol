"""Детальная страница проекта, дашборды и формы создания."""
import json
from collections import OrderedDict
from datetime import timedelta

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Avg, Count, F, Q, Sum
from django.db.models.functions import TruncDate, TruncQuarter
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.generic import DetailView, FormView, TemplateView, View

from drawings.models import Drawing
from reports.models import DailyReport, Photo, WorkRecord

from .forms import DrawingForm, StageForm, TaskForm
from .mixins import (
    ProjectAccessMixin,
    accessible_projects,
    can_create_report,
    can_manage_project,
    can_see_budget,
)
from users.team import team_workers

from .models import Notification, Project, Stage, StatusHistory, Task

User = get_user_model()

ACTIVE_TASKS = [Task.Status.OPEN, Task.Status.IN_PROGRESS]
TABS = ('overview', 'stages', 'tasks', 'reports', 'photos', 'drawings', 'history')


def _detail_url(project, tab=''):
    url = reverse('projects:detail', args=[project.pk])
    return f'{url}?tab={tab}' if tab else url


class ProjectDetailView(LoginRequiredMixin, ProjectAccessMixin, DetailView):
    model = Project
    template_name = 'projects/project_detail.html'
    context_object_name = 'project'

    def get_queryset(self):
        return (
            super().get_queryset()
            .select_related('contractor', 'customer')
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        project = self.object
        user = self.request.user
        today = timezone.localdate()
        tab = self.request.GET.get('tab', 'overview')
        if tab not in TABS:
            tab = 'overview'

        stages = list(project.stages.all())
        tasks_qs = project.tasks.select_related('assigned_to', 'stage')
        active_tasks = tasks_qs.filter(status__in=ACTIVE_TASKS)
        overdue_tasks = active_tasks.filter(due_date__lt=today)

        context.update({
            'active_tab': tab,
            'can_manage': can_manage_project(user, project),
            'can_see_budget': can_see_budget(user, project),
            'can_create_report': can_create_report(user),
            'stages': stages,
            'stage_form': context.get('stage_form') or StageForm(),
            'task_form': context.get('task_form') or TaskForm(project=project),
            'drawing_form': context.get('drawing_form') or DrawingForm(),
            'stats': {
                'stages_total': len(stages),
                'stages_completed': sum(1 for s in stages if s.status == Stage.Status.COMPLETED),
                'tasks_active': active_tasks.count(),
                'tasks_overdue': overdue_tasks.count(),
            },
            'stage_labels': json.dumps([s.name for s in stages], ensure_ascii=False),
            'stage_values': json.dumps([s.actual_progress for s in stages]),
            'budget_labels': json.dumps(['План', 'Факт'], ensure_ascii=False),
            'budget_values': json.dumps([float(project.budget), float(project.spent_budget)]),
        })

        filtered = tasks_qs
        status = self.request.GET.get('status', '')
        priority = self.request.GET.get('priority', '')
        assignee = self.request.GET.get('assignee', '')
        date_from = self.request.GET.get('date_from', '')
        date_to = self.request.GET.get('date_to', '')
        q = self.request.GET.get('q', '')
        if status:
            filtered = filtered.filter(status=status)
        if priority:
            filtered = filtered.filter(priority=priority)
        if assignee:
            filtered = filtered.filter(assigned_to_id=assignee)
        if date_from:
            filtered = filtered.filter(due_date__gte=date_from)
        if date_to:
            filtered = filtered.filter(due_date__lte=date_to)
        if q:
            filtered = filtered.filter(title__icontains=q)

        task_page = Paginator(filtered.order_by('-created_at'), 10).get_page(
            self.request.GET.get('tasks_page') or 1
        )
        context['task_page'] = task_page
        context['task_filters'] = {
            'status': status,
            'priority': priority,
            'assignee': assignee,
            'date_from': date_from,
            'date_to': date_to,
            'q': q,
        }
        context['task_statuses'] = Task.Status.choices
        context['task_priorities'] = Task.Priority.choices
        context['task_types'] = Task.TaskType.choices
        context['assignees'] = (
            tasks_qs.exclude(assigned_to__isnull=True)
            .values_list('assigned_to_id', 'assigned_to__first_name', 'assigned_to__last_name', 'assigned_to__username')
            .distinct()
        )

        reports = list(
            project.reports.select_related('reported_by').prefetch_related('photos')
        )
        context['reports'] = reports

        photos = Photo.objects.filter(daily_reports__project=project).select_related('uploaded_by').distinct()
        photo_date = self.request.GET.get('photo_date', '')
        photo_author = self.request.GET.get('photo_author', '')
        if photo_date:
            photos = photos.filter(uploaded_at__date=photo_date)
        if photo_author:
            photos = photos.filter(uploaded_by_id=photo_author)
        context['photos'] = photos.order_by('-uploaded_at')
        context['timelapse'] = [
            {
                'url': photo.file.url,
                'date': timezone.localtime(photo.uploaded_at).strftime('%d.%m.%Y'),
                'caption': photo.caption,
            }
            for photo in photos.order_by('uploaded_at')
            if photo.file
        ]
        context['photo_date'] = photo_date
        context['photo_author'] = photo_author
        context['photo_authors'] = (
            Photo.objects.filter(daily_reports__project=project, uploaded_by__isnull=False)
            .select_related('uploaded_by')
            .order_by('uploaded_by__last_name')
        )
        # unique authors
        seen = set()
        authors = []
        for photo in context['photo_authors']:
            if photo.uploaded_by_id not in seen:
                seen.add(photo.uploaded_by_id)
                authors.append(photo.uploaded_by)
        context['photo_authors'] = authors

        drawings = list(project.drawings.all())
        grouped = OrderedDict()
        for drawing in drawings:
            floor = drawing.floor or 'Без этажа'
            section = drawing.get_section_display() if drawing.section else 'Без раздела'
            grouped.setdefault((floor, section), []).append(drawing)
        context['drawing_groups'] = grouped
        context['drawing_sections'] = Drawing.Section.choices

        history_qs = (
            StatusHistory.objects.filter(
                Q(project=project) | Q(stage__project=project) | Q(task__project=project)
            )
            .distinct()
            .select_related('changed_by', 'task', 'stage', 'project')
            .order_by('-changed_at')
        )
        context['recent_history'] = list(history_qs[:10])
        context['history_page'] = Paginator(history_qs, 20).get_page(
            self.request.GET.get('history_page') or 1
        )
        return context


class _ProjectFormMixin(LoginRequiredMixin, ProjectAccessMixin):
    tab = 'overview'

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()
        self.project = self.get_project()
        if not can_manage_project(request.user, self.project):
            raise PermissionDenied('Недостаточно прав для изменения проекта.')
        return super().dispatch(request, *args, **kwargs)

    def get(self, request, *args, **kwargs):
        return redirect(self.get_success_url())

    def get_success_url(self):
        return _detail_url(self.project, self.tab)

    def form_invalid(self, form):
        messages.error(self.request, form.errors.as_text())
        return redirect(self.get_success_url())


class StageCreateView(_ProjectFormMixin, FormView):
    form_class = StageForm
    tab = 'stages'

    def form_valid(self, form):
        stage = form.save(commit=False)
        stage.project = self.project
        stage.save()
        messages.success(self.request, 'Этап добавлен.')
        return super().form_valid(form)


class StageUpdateView(_ProjectFormMixin, FormView):
    form_class = StageForm
    tab = 'stages'

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['instance'] = get_object_or_404(
            Stage, pk=self.kwargs['stage_pk'], project=self.project,
        )
        return kwargs

    def form_valid(self, form):
        form.save()
        messages.success(self.request, 'Этап обновлён.')
        return super().form_valid(form)


class StageDeleteView(_ProjectFormMixin, View):
    tab = 'stages'

    def post(self, request, *args, **kwargs):
        stage = get_object_or_404(Stage, pk=kwargs['stage_pk'], project=self.project)
        stage.delete()
        messages.success(request, 'Этап удалён.')
        return redirect(_detail_url(self.project, 'stages'))


class TaskCreateView(_ProjectFormMixin, FormView):
    form_class = TaskForm
    tab = 'tasks'

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['project'] = self.project
        kwargs['assigner'] = self.request.user
        return kwargs

    def form_valid(self, form):
        task = form.save(commit=False)
        task.project = self.project
        task.created_by = self.request.user
        task.save()
        messages.success(self.request, 'Задача создана.')
        return super().form_valid(form)


class DrawingCreateView(_ProjectFormMixin, FormView):
    form_class = DrawingForm
    tab = 'drawings'

    def form_valid(self, form):
        drawing = form.save(commit=False)
        drawing.project = self.project
        drawing.uploaded_by = self.request.user
        drawing.save()
        messages.success(self.request, 'Чертёж загружен.')
        return super().form_valid(form)


class ReportCreateView(LoginRequiredMixin, ProjectAccessMixin, View):
    template_name = 'projects/report_create.html'

    def dispatch(self, request, *args, **kwargs):
        self.project = self.get_project()
        if not can_create_report(request.user):
            raise PermissionDenied('Создавать отчёты могут рабочие и подрядчики.')
        return super().dispatch(request, *args, **kwargs)

    def get(self, request, *args, **kwargs):
        return render(request, self.template_name, {'project': self.project})

    def post(self, request, *args, **kwargs):
        report_date = request.POST.get('report_date') or timezone.localdate().isoformat()
        existing = DailyReport.objects.filter(project=self.project, report_date=report_date)
        if request.user.role == 'WORKER':
            existing = existing.filter(reported_by=request.user)
            duplicate = 'Вы уже сдали отчёт за эту дату.'
        else:
            existing = existing.exclude(reported_by__role='WORKER')
            duplicate = 'Журнал за эту дату уже есть.'
        if existing.exists():
            messages.error(request, duplicate)
            return redirect(_detail_url(self.project, 'reports'))
        DailyReport.objects.create(
            project=self.project,
            report_date=report_date,
            completed_works=request.POST.get('completed_works', ''),
            weather=request.POST.get('weather', ''),
            problems=request.POST.get('problems', ''),
            reported_by=request.user,
        )
        messages.success(request, 'Отчёт сохранён.')
        return redirect(_detail_url(self.project, 'reports'))


class DashboardView(LoginRequiredMixin, TemplateView):
    def get_template_names(self):
        role = getattr(self.request.user, 'role', '')
        if role == 'CONTRACTOR':
            return ['projects/contractor_dashboard.html']
        if role == 'WORKER':
            return ['projects/worker_dashboard.html']
        return ['projects/admin_dashboard.html']

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        if user.role == 'CONTRACTOR':
            context.update(self._contractor_context(user))
        elif user.role == 'WORKER':
            context.update(self._worker_context(user))
        else:
            context.update(self._admin_context())
        return context

    def _admin_context(self):
        today = timezone.localdate()
        projects = Project.objects.all()
        risky = projects.annotate(
            avg_actual=Avg('stages__actual_progress'),
            avg_planned=Avg('stages__planned_progress'),
            overdue_stages=Count(
                'stages',
                filter=Q(stages__planned_end_date__lt=today)
                & ~Q(stages__status=Stage.Status.COMPLETED),
            ),
            delayed_stages=Count(
                'stages',
                filter=Q(stages__status=Stage.Status.DELAYED),
            ),
        ).filter(
            Q(overdue_stages__gt=0)
            | Q(delayed_stages__gt=0)
            | Q(avg_actual__lt=F('avg_planned') - 20)
        )
        top = list(
            projects.annotate(progress=Avg('stages__actual_progress'))
            .order_by(F('progress').desc(nulls_last=True))[:10]
        )
        status_rows = list(projects.values('status').annotate(total=Count('id')).order_by('status'))
        status_labels = []
        status_values = []
        labels_map = dict(Project.Status.choices)
        for row in status_rows:
            status_labels.append(labels_map.get(row['status'], row['status']))
            status_values.append(row['total'])

        history = (
            StatusHistory.objects.select_related('changed_by', 'project', 'task', 'stage')
            .order_by('-changed_at')[:10]
        )
        soon = (
            Task.objects.filter(
                due_date__gte=today,
                due_date__lte=today + timedelta(days=7),
                status__in=ACTIVE_TASKS,
            )
            .select_related('project', 'assigned_to')
            .order_by('due_date')
        )
        return {
            'total_projects': projects.count(),
            'active_projects': projects.filter(status=Project.Status.IN_PROGRESS).count(),
            'risky_projects': risky.count(),
            'overdue_projects': projects.exclude(
                status__in=[Project.Status.COMPLETED, Project.Status.CANCELLED],
            ).filter(planned_end_date__lt=today).count(),
            'top_labels': json.dumps([p.name for p in top], ensure_ascii=False),
            'top_values': json.dumps([round(p.progress or 0) for p in top]),
            'status_labels': json.dumps(status_labels, ensure_ascii=False),
            'status_values': json.dumps(status_values),
            'recent_history': history,
            'upcoming_tasks': soon,
            **self._city_analytics(),
        }

    def _city_analytics(self):
        """Бюджет, кварталы, рискованные объекты и рейтинг подрядчиков."""
        money = Project.objects.aggregate(
            total_budget=Sum('budget'),
            total_spent=Sum('spent_budget'),
        )
        total_budget = money['total_budget'] or 0
        total_spent = money['total_spent'] or 0
        if total_budget:
            budget_percent = round(float(total_spent) / float(total_budget) * 100, 1)
        else:
            budget_percent = 0

        quarterly_budget = []
        quarter_rows = (
            Project.objects.annotate(period=TruncQuarter('created_at'))
            .values('period')
            .annotate(spent=Sum('spent_budget'))
            .order_by('period')
        )
        for row in quarter_rows:
            period = row['period']
            if period is None:
                continue
            quarter = (period.month - 1) // 3 + 1
            quarterly_budget.append({
                'quarter': f'Q{quarter} {period.year}',
                'spent': float(row['spent'] or 0),
            })

        lag = Q(stages__planned_progress__gt=F('stages__actual_progress') + 20)
        delayed = Q(stages__status=Stage.Status.DELAYED)
        risky_project_list = list(
            Project.objects.annotate(
                problem_stages=Count('stages', filter=delayed | lag, distinct=True),
            )
            .filter(problem_stages__gt=0)
            .order_by('-problem_stages', 'name')[:10]
        )

        finished = [Task.Status.RESOLVED, Task.Status.CLOSED]
        rating = []
        contractors = User.objects.filter(role=User.Role.CONTRACTOR).order_by('company', 'last_name')
        for contractor in contractors:
            avg_rating = WorkRecord.objects.filter(
                project__contractor=contractor,
            ).aggregate(avg_rating=Avg('quality_rating'))['avg_rating']
            done = Task.objects.filter(project__contractor=contractor, status__in=finished)
            total_done = done.count()
            on_time = done.annotate(done_on=TruncDate('completed_at')).filter(
                due_date__isnull=False,
                completed_at__isnull=False,
                done_on__lte=F('due_date'),
            ).count()
            on_time_percent = round(on_time / total_done * 100) if total_done else 0
            rating.append({
                'contractor': contractor,
                'company': contractor.company or contractor.display_name,
                'avg_rating': avg_rating,
                'stars': int(round(avg_rating)) if avg_rating is not None else 0,
                'on_time_percent': on_time_percent,
                'completed_projects': contractor.contractor_projects.filter(
                    status=Project.Status.COMPLETED,
                ).count(),
            })
        rating.sort(key=lambda row: (row['avg_rating'] is None, -(row['avg_rating'] or 0)))

        return {
            'total_budget': total_budget,
            'total_spent': total_spent,
            'budget_percent': min(budget_percent, 100),
            'budget_percent_label': budget_percent,
            'quarterly_budget': quarterly_budget,
            'quarter_labels': json.dumps(
                [row['quarter'] for row in quarterly_budget], ensure_ascii=False,
            ),
            'quarter_values': json.dumps([row['spent'] for row in quarterly_budget]),
            'risky_project_list': risky_project_list,
            'contractor_rating': rating[:10],
        }

    def _contractor_context(self, user):
        projects = list(
            Project.objects.filter(contractor=user)
            .annotate(
                progress=Avg('stages__actual_progress'),
                active_tasks=Count(
                    'tasks',
                    filter=Q(tasks__status__in=ACTIVE_TASKS),
                ),
            )
            .order_by('name')
        )
        team_tasks = (
            Task.objects.filter(project__contractor=user, status__in=ACTIVE_TASKS)
            .select_related('project', 'assigned_to')
            .order_by('project__name', 'due_date')
        )
        grouped = OrderedDict()
        for task in team_tasks:
            grouped.setdefault(task.project, []).append(task)
        reports = (
            DailyReport.objects.filter(project__contractor=user)
            .select_related('project', 'reported_by')
            .order_by('-report_date')[:5]
        )
        return {
            'my_projects': projects,
            'team_groups': grouped,
            'recent_reports': reports,
        }

    def _worker_context(self, user):
        tasks = (
            Task.objects.filter(assigned_to=user, status__in=ACTIVE_TASKS)
            .select_related('project')
            .order_by('project__name', 'due_date')
        )
        grouped = OrderedDict()
        for task in tasks:
            grouped.setdefault(task.project, []).append(task)
        deadlines = tasks.exclude(due_date__isnull=True).order_by('due_date')
        today = timezone.localdate()
        profile = getattr(user, 'worker_profile', None)
        return {
            'task_groups': grouped,
            'deadlines': deadlines[:3],
            'worker_profile': profile,
            'report_project': next(iter(grouped), None),
            'open_count': tasks.filter(status=Task.Status.OPEN).count(),
            'progress_count': tasks.filter(status=Task.Status.IN_PROGRESS).count(),
            'overdue_count': tasks.filter(due_date__lt=today).count(),
            'today_count': tasks.filter(due_date=today).count(),
        }


class TaskListView(LoginRequiredMixin, View):
    """Список задач: рабочий видит свои, подрядчик — по своим объектам."""

    template_name = 'projects/task_list.html'

    def visible_tasks(self, user):
        tasks = Task.objects.select_related('project', 'assigned_to', 'assigned_to__employer', 'stage')
        if user.is_superuser or user.role == 'ADMIN':
            return tasks
        if user.role == 'CONTRACTOR':
            return tasks.filter(project__contractor=user)
        if user.role == 'WORKER':
            return tasks.filter(assigned_to=user)
        return tasks.none()

    def get(self, request):
        filters = {
            'status': request.GET.get('status') or '',
            'priority': request.GET.get('priority') or '',
            'project': request.GET.get('project') or '',
            'q': request.GET.get('q') or '',
        }
        tasks = self.visible_tasks(request.user)
        if filters['status']:
            tasks = tasks.filter(status=filters['status'])
        if filters['priority']:
            tasks = tasks.filter(priority=filters['priority'])
        if filters['project']:
            tasks = tasks.filter(project_id=filters['project'])
        if filters['q']:
            tasks = tasks.filter(title__icontains=filters['q'])
        ordered = list(tasks.order_by('due_date', '-priority', '-created_at'))
        board = None
        page = None
        if request.user.role == 'WORKER':
            board = [
                {
                    'value': value,
                    'label': label,
                    'tasks': [task for task in ordered if task.status == value],
                }
                for value, label in Task.Status.choices
            ]
        else:
            page = Paginator(ordered, 20).get_page(request.GET.get('page'))
        can_assign = request.user.is_superuser or request.user.role in ('ADMIN', 'CONTRACTOR')
        return render(request, self.template_name, {
            'page_obj': page,
            'board': board,
            'filters': filters,
            'projects': accessible_projects(request.user).order_by('name'),
            'statuses': Task.Status.choices,
            'priorities': Task.Priority.choices,
            'can_assign': can_assign,
            'assign_companies': request.user.is_superuser or request.user.role == User.Role.ADMIN,
            'workers': self._assignable_workers(request.user) if can_assign else [],
        })

    def _assignable_workers(self, user):
        if user.is_superuser or user.role == User.Role.ADMIN:
            return User.objects.filter(
                role=User.Role.CONTRACTOR, is_moderated=True,
            ).order_by('company', 'last_name', 'first_name', 'username')
        if user.role == User.Role.CONTRACTOR:
            return team_workers(user)
        return User.objects.none()

    def post(self, request):
        task = get_object_or_404(self.visible_tasks(request.user), pk=request.POST.get('task_id'))
        changed = False
        new_status = request.POST.get('status')
        allowed = {value for value, _label in Task.Status.choices}
        if new_status in allowed and new_status != task.status:
            task.status = new_status
            if new_status in (Task.Status.RESOLVED, Task.Status.CLOSED) and task.completed_at is None:
                task.completed_at = timezone.now()
            changed = True
        can_assign = request.user.is_superuser or request.user.role in ('ADMIN', 'CONTRACTOR')
        assigns_company = request.user.is_superuser or request.user.role == User.Role.ADMIN
        if can_assign and 'assigned_to' in request.POST:
            raw = (request.POST.get('assigned_to') or '').strip()
            role = User.Role.CONTRACTOR if assigns_company else User.Role.WORKER
            assignee = User.objects.filter(pk=raw, role=role).first() if raw else None
            keeps_worker = (
                assigns_company and assignee and task.assigned_to_id
                and task.assigned_to.employer_id == assignee.pk
            )
            if raw and assignee is None:
                messages.error(
                    request,
                    'Поручить задачу можно только подрядчику.' if assigns_company
                    else 'Исполнителем можно назначить только рабочего.',
                )
            elif keeps_worker:
                pass
            elif (assignee.pk if assignee else None) != task.assigned_to_id:
                task.assigned_to = assignee
                changed = True
                if assignee:
                    Notification.objects.create(
                        user=assignee,
                        notification_type=Notification.NotificationType.TASK_ASSIGNED,
                        title='Назначена задача',
                        message=f'«{task.title}» на объекте «{task.project.name}».',
                        related_project=task.project,
                        related_task=task,
                    )
        if changed:
            task.save()
            messages.success(request, 'Задача обновлена.')
        next_url = request.POST.get('next') or ''
        if not next_url.startswith('/tasks'):
            next_url = reverse('tasks')
        return redirect(next_url)
