"""Ежедневные отчёты, выработка и табели."""
import calendar
from collections import defaultdict

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views import View
from django.views.generic import FormView

from checkin.models import DailyCheckIn
from gamification.utils import add_xp
from projects.mixins import accessible_projects
from projects.models import Notification, Project

from .forms import DailyReportForm, WorkRecordApproveForm, WorkRecordForm
from .models import DailyReport, Photo, Timesheet, WorkRecord
from .signals import grant_report_rewards

User = get_user_model()


class ReportAuthorMixin(LoginRequiredMixin):
    """Создавать отчёты могут только рабочий и подрядчик."""

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return super().dispatch(request, *args, **kwargs)
        if request.user.role not in (User.Role.WORKER, User.Role.CONTRACTOR):
            raise PermissionDenied('Отчёты создают рабочие и подрядчики.')
        return super().dispatch(request, *args, **kwargs)


def _save_photos(report, files, user):
    for uploaded in files or []:
        photo = Photo.objects.create(file=uploaded, uploaded_by=user, caption=uploaded.name)
        report.photos.add(photo)


def _notify_customer(report):
    customer_id = report.project.customer_id
    if not customer_id:
        return
    Notification.objects.create(
        user_id=customer_id,
        notification_type=Notification.NotificationType.COMMENT_ADDED,
        title='Новый ежедневный отчёт',
        message=f'«{report.project.name}», {report.report_date:%d.%m.%Y}',
        related_project=report.project,
    )


class DailyReportListView(LoginRequiredMixin, View):
    template_name = 'reports/report_list.html'

    def get(self, request):
        reports = (
            DailyReport.objects.filter(project__in=accessible_projects(request.user))
            .select_related('project', 'reported_by')
            .order_by('-report_date', '-created_at')
        )
        page = Paginator(reports, 20).get_page(request.GET.get('page'))
        return render(request, self.template_name, {'page_obj': page})


class DailyReportCreateView(ReportAuthorMixin, FormView):
    form_class = DailyReportForm
    template_name = 'reports/report_form.html'

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['user'] = self.request.user
        return kwargs

    def get_initial(self):
        initial = super().get_initial()
        project_id = self.request.GET.get('project_id')
        if project_id and accessible_projects(self.request.user).filter(pk=project_id).exists():
            initial['project'] = project_id
        return initial

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['is_worker'] = self.request.user.role == User.Role.WORKER
        context['heading'] = 'Отчёт за смену' if context['is_worker'] else 'Журнал объекта'
        project_id = self.request.GET.get('project_id') or self.request.POST.get('project')
        if project_id:
            context['cancel_url'] = reverse('projects:detail', args=[project_id]) + '?tab=reports'
        else:
            context['cancel_url'] = reverse('reports:index')
        return context

    def form_valid(self, form):
        report = form.save(commit=False)
        report.reported_by = self.request.user
        report._defer_reward = True
        report.save()
        _save_photos(report, form.cleaned_data.get('photos'), self.request.user)
        grant_report_rewards(report)
        _notify_customer(report)
        messages.success(self.request, 'Отчёт сохранён.')
        return redirect(reverse('projects:detail', args=[report.project_id]) + '?tab=reports')


class DailyReportUpdateView(LoginRequiredMixin, FormView):
    form_class = DailyReportForm
    template_name = 'reports/report_form.html'

    def dispatch(self, request, *args, **kwargs):
        self.report = get_object_or_404(
            DailyReport.objects.select_related('project'),
            pk=kwargs['pk'],
            project__in=accessible_projects(request.user),
        )
        if self.report.reported_by_id != request.user.id:
            raise PermissionDenied('Редактировать отчёт может только его автор.')
        return super().dispatch(request, *args, **kwargs)

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['user'] = self.request.user
        kwargs['instance'] = self.report
        return kwargs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['is_worker'] = self.request.user.role == User.Role.WORKER
        context['heading'] = 'Изменить отчёт за смену' if context['is_worker'] else 'Изменить журнал'
        context['report'] = self.report
        context['cancel_url'] = reverse('projects:detail', args=[self.report.project_id]) + '?tab=reports'
        return context

    def form_valid(self, form):
        report = form.save()
        _save_photos(report, form.cleaned_data.get('photos'), self.request.user)
        messages.success(self.request, 'Отчёт обновлён.')
        return redirect(reverse('projects:detail', args=[report.project_id]) + '?tab=reports')


class DailyReportDeleteView(LoginRequiredMixin, View):
    template_name = 'reports/report_confirm_delete.html'

    def dispatch(self, request, *args, **kwargs):
        self.report = get_object_or_404(
            DailyReport.objects.select_related('project'),
            pk=kwargs['pk'],
            project__in=accessible_projects(request.user),
        )
        if self.report.reported_by_id != request.user.id:
            raise PermissionDenied('Удалить отчёт может только его автор.')
        return super().dispatch(request, *args, **kwargs)

    def get(self, request, *args, **kwargs):
        return render(request, self.template_name, {'report': self.report})

    def post(self, request, *args, **kwargs):
        project_id = self.report.project_id
        self.report.delete()
        messages.success(request, 'Отчёт удалён.')
        return redirect(reverse('projects:detail', args=[project_id]) + '?tab=reports')


class WorkRecordListView(LoginRequiredMixin, View):
    template_name = 'reports/work_record_list.html'

    def get(self, request):
        records = WorkRecord.objects.filter(
            project__in=accessible_projects(request.user),
        ).select_related('worker', 'project', 'approved_by')
        if request.user.role == User.Role.WORKER:
            records = records.filter(worker=request.user)
        date_from = request.GET.get('date_from') or ''
        date_to = request.GET.get('date_to') or ''
        project_id = request.GET.get('project') or ''
        work_type = request.GET.get('work_type') or ''
        if date_from:
            records = records.filter(date__gte=date_from)
        if date_to:
            records = records.filter(date__lte=date_to)
        if project_id:
            records = records.filter(project_id=project_id)
        if work_type:
            records = records.filter(work_type=work_type)
        page = Paginator(records.order_by('-date', '-created_at'), 20).get_page(request.GET.get('page'))
        return render(request, self.template_name, {
            'page_obj': page,
            'projects': accessible_projects(request.user),
            'work_types': WorkRecordForm.base_fields['work_type'].choices,
            'filters': {
                'date_from': date_from,
                'date_to': date_to,
                'project': project_id,
                'work_type': work_type,
            },
            'can_approve': request.user.role == User.Role.CONTRACTOR,
        })


class WorkRecordCreateView(ReportAuthorMixin, FormView):
    form_class = WorkRecordForm
    template_name = 'reports/work_record_form.html'

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['user'] = self.request.user
        return kwargs

    def form_valid(self, form):
        record = form.save(commit=False)
        if self.request.user.role == User.Role.WORKER:
            record.worker = self.request.user
            record.quality_rating = None
            record.approved_by = None
        record.save()
        messages.success(self.request, 'Запись о выработке сохранена.')
        return redirect('reports:work_records')


class WorkRecordApproveView(LoginRequiredMixin, View):
    template_name = 'reports/work_record_approve.html'

    def dispatch(self, request, *args, **kwargs):
        if request.user.role != User.Role.CONTRACTOR:
            raise PermissionDenied('Подтверждать выработку может подрядчик.')
        self.record = get_object_or_404(
            WorkRecord.objects.select_related('worker', 'project', 'task'),
            pk=kwargs['pk'],
            project__contractor=request.user,
        )
        return super().dispatch(request, *args, **kwargs)

    def get(self, request, *args, **kwargs):
        return render(request, self.template_name, {
            'record': self.record,
            'form': WorkRecordApproveForm(),
        })

    def post(self, request, *args, **kwargs):
        if self.record.approved_by_id:
            messages.info(request, 'Запись уже подтверждена.')
            return redirect('reports:work_records')
        form = WorkRecordApproveForm(request.POST)
        if not form.is_valid():
            return render(request, self.template_name, {'record': self.record, 'form': form})
        rating = form.cleaned_data['quality_rating']
        self.record.quality_rating = rating
        self.record.approved_by = request.user
        self.record.save(update_fields=['quality_rating', 'approved_by'])
        worker = self.record.worker
        if rating >= 4:
            add_xp(worker, 10, 'Качественная работа')
        elif rating == 3:
            add_xp(worker, 5, 'Работа принята')
        profile = getattr(worker, 'worker_profile', None)
        if profile is not None:
            profile.completed_tasks += 1
            task = self.record.task
            if task is None or task.due_date is None or task.due_date >= self.record.date:
                profile.on_time_tasks += 1
            profile.save(update_fields=['completed_tasks', 'on_time_tasks'])
        messages.success(request, 'Выработка подтверждена.')
        return redirect('reports:work_records')


def _team(user):
    if user.role == User.Role.WORKER:
        return User.objects.filter(pk=user.pk)
    if user.role == User.Role.CONTRACTOR:
        from users.team import team_workers
        return team_workers(user)
    return User.objects.filter(role=User.Role.WORKER)


def _hours(checkin):
    if checkin.check_out_time:
        delta = checkin.check_out_time - checkin.check_in_time
        return max(0, round(delta.total_seconds() / 3600, 2))
    return 8


class TimesheetCurrentView(LoginRequiredMixin, View):
    def get(self, request):
        today = timezone.localdate()
        return redirect('reports:timesheet', year=today.year, month=today.month)


class TimesheetView(LoginRequiredMixin, View):
    template_name = 'reports/timesheet.html'

    def get(self, request, year, month):
        if month < 1 or month > 12:
            raise PermissionDenied('Некорректный месяц.')
        workers = list(_team(request.user).order_by('last_name', 'first_name', 'username'))
        days = list(range(1, calendar.monthrange(year, month)[1] + 1))
        checkins = DailyCheckIn.objects.filter(
            worker__in=workers,
            check_in_time__year=year,
            check_in_time__month=month,
        ).select_related('worker')
        grid = defaultdict(lambda: defaultdict(float))
        for checkin in checkins:
            day = timezone.localtime(checkin.check_in_time).day
            grid[checkin.worker_id][day] += _hours(checkin)
        rows = []
        day_totals = {day: 0 for day in days}
        total_hours = 0
        total_days = 0
        overtime = 0
        for worker in workers:
            cells = []
            worker_total = 0
            for day in days:
                value = round(grid[worker.pk].get(day, 0), 2)
                cells.append(value or '')
                if value:
                    day_totals[day] += value
                    worker_total += value
                    total_days += 1
                    overtime += max(0, value - 8)
            total_hours += worker_total
            sheet, _created = Timesheet.objects.get_or_create(
                worker=worker, year=year, month=month,
            )
            rows.append({
                'worker': worker,
                'cells': cells,
                'total': round(worker_total, 2),
                'sheet': sheet,
            })
        prev_month, prev_year = (12, year - 1) if month == 1 else (month - 1, year)
        next_month, next_year = (1, year + 1) if month == 12 else (month + 1, year)
        return render(request, self.template_name, {
            'year': year,
            'month': month,
            'month_name': Timesheet.MONTH_NAMES.get(month, ''),
            'days': days,
            'rows': rows,
            'day_totals': [round(day_totals[day], 2) or '' for day in days],
            'total_hours': round(total_hours, 2),
            'total_days': total_days,
            'overtime_hours': round(overtime, 2),
            'prev_year': prev_year,
            'prev_month': prev_month,
            'next_year': next_year,
            'next_month': next_month,
            'is_worker': request.user.role == User.Role.WORKER,
            'is_contractor': request.user.role == User.Role.CONTRACTOR,
        })

    def post(self, request, year, month):
        action = request.POST.get('action')
        worker_id = request.POST.get('worker_id') or request.user.id
        sheet = get_object_or_404(Timesheet, worker_id=worker_id, year=year, month=month)
        if action == 'submit' and request.user.role == User.Role.WORKER and sheet.worker_id == request.user.id:
            sheet.status = Timesheet.Status.SUBMITTED
            sheet.save(update_fields=['status'])
            messages.success(request, 'Табель отправлен на подтверждение.')
        elif action == 'approve' and request.user.role == User.Role.CONTRACTOR:
            sheet.status = Timesheet.Status.APPROVED
            sheet.approved_by = request.user
            sheet.save(update_fields=['status', 'approved_by'])
            messages.success(request, 'Табель подтверждён.')
        elif action == 'reject' and request.user.role == User.Role.CONTRACTOR:
            sheet.status = Timesheet.Status.REJECTED
            sheet.approved_by = request.user
            sheet.save(update_fields=['status', 'approved_by'])
            messages.success(request, 'Табель отклонён.')
        else:
            raise PermissionDenied('Это действие недоступно.')
        return redirect('reports:timesheet', year=year, month=month)
