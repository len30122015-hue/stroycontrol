"""Вход, профиль и команда прораба."""
from django.contrib import messages
from django.contrib.auth import get_user_model, login, views as auth_views
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied
from django.db.models import Count, IntegerField, Q, Value
from django.db.models.functions import Coalesce
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views import View
from django.views.generic import FormView, TemplateView

from gamification.forms import RewardForm
from gamification.models import Commendation
from gamification.utils import grant_commendation

from projects.models import Notification, Project, Task
from reports.models import DailyReport

from .forms import CompanyTaskForm, CrewMemberForm, RegisterForm, ensure_invite_code
from .team import can_view_profile, team_workers

User = get_user_model()
ACTIVE = [Task.Status.OPEN, Task.Status.IN_PROGRESS]


class LoginView(auth_views.LoginView):
    template_name = 'users/login.html'


class LogoutView(auth_views.LogoutView):
    next_page = 'landing:home'


class RegisterView(FormView):
    template_name = 'users/register.html'
    form_class = RegisterForm

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            return redirect('projects:map')
        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form):
        user = form.save()
        login(self.request, user, backend='django.contrib.auth.backends.ModelBackend')
        if user.is_contractor:
            for admin in User.objects.filter(role=User.Role.ADMIN, is_active=True):
                Notification.objects.create(
                    user=admin,
                    notification_type=Notification.NotificationType.STATUS_CHANGED,
                    title='Новая заявка подрядчика',
                    message=f'{user.company}: {user.display_name} ждёт модерации.',
                )
            messages.success(
                self.request,
                'Заявка отправлена. Аккаунт заработает после проверки администрацией города.',
            )
        else:
            messages.success(
                self.request,
                f'Вы в команде {user.employer.company or user.employer.display_name}.',
            )
        return redirect('users:profile')


class ProfileView(LoginRequiredMixin, TemplateView):
    template_name = 'users/profile.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user_id = self.request.GET.get('user')
        if user_id:
            profile_user = get_object_or_404(User, pk=user_id)
        else:
            profile_user = self.request.user
        if not can_view_profile(self.request.user, profile_user):
            raise Http404
        if profile_user.is_worker:
            member_tasks = (
                Task.objects.filter(assigned_to=profile_user)
                .select_related('project')
                .order_by('due_date', '-priority')
            )
            context['profile_user'] = profile_user
            context['member_tasks'] = member_tasks
            context['open_task_count'] = member_tasks.filter(status__in=ACTIVE).count()
            context['commendations'] = (
                Commendation.objects.filter(worker=profile_user).select_related('given_by')[:12]
            )
            context['reward_form'] = RewardForm()
            context['can_reward'] = (
                self.request.user.is_contractor and profile_user.employer_id == self.request.user.pk
            )
            context['projects'] = Project.objects.none()
            context['workers'] = []
            context['report_count'] = 0
            return context
        if profile_user.is_contractor:
            if profile_user.pk == self.request.user.pk:
                ensure_invite_code(profile_user)
            projects = Project.objects.filter(contractor=profile_user)
            workers = team_workers(profile_user)
        elif profile_user.is_city_admin:
            projects = Project.objects.filter(customer=profile_user)
            workers = User.objects.none()
            contractors = (
                User.objects.filter(role=User.Role.CONTRACTOR, is_moderated=True)
                .order_by('company', 'last_name', 'first_name')
            )
            context['contractors'] = (
                User.objects.filter(
                    role=User.Role.CONTRACTOR,
                    contractor_projects__customer=profile_user,
                )
                .distinct()
                .order_by('company', 'last_name')
            )
            context['task_form'] = kwargs.get('task_form') or CompanyTaskForm(
                projects=projects, contractors=contractors,
            )
        else:
            projects = Project.objects.none()
            workers = User.objects.none()
        projects = projects.annotate(open_tasks=Count('tasks', distinct=True)).order_by('name')
        context['profile_user'] = profile_user
        context['projects'] = projects
        context['workers'] = workers
        context['report_count'] = DailyReport.objects.filter(project__in=projects).count()
        context['open_task_count'] = Task.objects.filter(
            project__in=projects,
            status__in=[Task.Status.OPEN, Task.Status.IN_PROGRESS],
        ).count()
        return context

    def post(self, request):
        if not request.user.is_city_admin and not request.user.is_superuser:
            raise PermissionDenied
        projects = Project.objects.filter(customer=request.user)
        contractors = User.objects.filter(
            role=User.Role.CONTRACTOR, is_moderated=True,
        ).order_by('company', 'last_name', 'first_name')
        form = CompanyTaskForm(request.POST, projects=projects, contractors=contractors)
        if not form.is_valid():
            return self.render_to_response(self.get_context_data(task_form=form))
        contractor = form.cleaned_data['contractor']
        project = form.cleaned_data['project']
        task = Task.objects.create(
            project=project,
            title=form.cleaned_data['title'],
            assigned_to=contractor,
            created_by=request.user,
            due_date=form.cleaned_data['due_date'],
            task_type=Task.TaskType.WORK,
            priority=Task.Priority.MEDIUM,
            status=Task.Status.OPEN,
        )
        Notification.objects.create(
            user=contractor,
            notification_type=Notification.NotificationType.TASK_ASSIGNED,
            title='Назначена задача',
            message=f'«{task.title}» на объекте «{project.name}».',
            related_project=project,
            related_task=task,
        )
        company = contractor.company or contractor.display_name
        messages.success(request, f'«{task.title}» поручена {company}.')
        return redirect('users:profile')


class SettingsView(LoginRequiredMixin, TemplateView):
    template_name = 'users/settings.html'


class TeamView(LoginRequiredMixin, TemplateView):
    """Команда подрядчика: профили рабочих и добавление новых."""

    template_name = 'users/team.html'

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return super().dispatch(request, *args, **kwargs)
        if request.user.role not in (User.Role.ADMIN, User.Role.CONTRACTOR) and not request.user.is_superuser:
            raise PermissionDenied
        return super().dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        context['form'] = kwargs.get('form') or CrewMemberForm()
        if user.is_contractor:
            context['crew'] = self._annotated(team_workers(user))
            context['groups'] = []
        else:
            context['crew'] = []
            contractors = User.objects.filter(role=User.Role.CONTRACTOR).order_by('company', 'last_name')
            context['groups'] = [
                {'contractor': contractor, 'crew': self._annotated(team_workers(contractor))}
                for contractor in contractors
            ]
        return context

    def _annotated(self, workers):
        return (
            User.objects.filter(pk__in=workers.values('pk'))
            .annotate(
                open_tasks=Count(
                    'assigned_tasks',
                    filter=Q(assigned_tasks__status__in=ACTIVE),
                    distinct=True,
                ),
                xp=Coalesce(
                    'worker_profile__experience_points',
                    Value(0),
                    output_field=IntegerField(),
                ),
            )
            .order_by('last_name', 'first_name', 'username')
        )

    def post(self, request):
        if not request.user.is_contractor:
            raise PermissionDenied
        action = request.POST.get('action')
        if action == 'reward':
            worker = get_object_or_404(team_workers(request.user), pk=request.POST.get('member'))
            form = RewardForm(request.POST)
            if form.is_valid():
                grant_commendation(
                    request.user, worker, form.cleaned_data['title'], form.cleaned_data['xp'],
                )
                messages.success(
                    request,
                    f'{worker.display_name}: «{form.cleaned_data["title"]}», +{form.cleaned_data["xp"]} XP.',
                )
            else:
                messages.error(request, ' '.join(
                    error for errors in form.errors.values() for error in errors
                ))
            return redirect(self._reward_next(request))
        if action == 'remove':
            member = get_object_or_404(
                User, pk=request.POST.get('member'), role=User.Role.WORKER, employer=request.user,
            )
            member.employer = None
            member.save(update_fields=['employer'])
            messages.success(request, f'{member.display_name} убран из команды. Учётная запись сохранена.')
            return redirect('users:team')
        form = CrewMemberForm(request.POST)
        if not form.is_valid():
            return self.render_to_response(self.get_context_data(form=form))
        member = User.objects.create_user(
            username=form.cleaned_data['username'],
            password=form.cleaned_data['password'],
            role=User.Role.WORKER,
            first_name=form.cleaned_data['first_name'],
            last_name=form.cleaned_data['last_name'],
            phone=form.cleaned_data['phone'].strip(),
            specialization=form.cleaned_data['specialization'].strip(),
            employer=request.user,
        )
        messages.success(
            request,
            f'{member.display_name} добавлен в команду. Логин: {member.username}.',
        )
        return redirect('users:team')

    def _reward_next(self, request):
        target = request.POST.get('next') or ''
        allowed = url_has_allowed_host_and_scheme(
            target, allowed_hosts={request.get_host()}, require_https=request.is_secure(),
        )
        if allowed and (target.startswith('/team') or target.startswith('/users/profile')):
            return target
        return reverse('users:team')


class AdminRequiredMixin(LoginRequiredMixin):
    """Страницы городской администрации."""

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return super().dispatch(request, *args, **kwargs)
        if request.user.role != User.Role.ADMIN:
            raise PermissionDenied
        return super().dispatch(request, *args, **kwargs)


class ContractorModerationView(AdminRequiredMixin, TemplateView):
    template_name = 'users/contractor_moderation.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['pending_contractors'] = User.objects.filter(
            role=User.Role.CONTRACTOR,
            is_moderated=False,
            is_active=True,
        ).order_by('created_at')
        return context


class ContractorApproveView(AdminRequiredMixin, View):
    def post(self, request, pk):
        contractor = get_object_or_404(User, pk=pk, role=User.Role.CONTRACTOR)
        contractor.is_moderated = True
        contractor.save(update_fields=['is_moderated'])
        Notification.objects.create(
            user=contractor,
            notification_type=Notification.NotificationType.STATUS_CHANGED,
            title='Аккаунт подтверждён',
            message='Ваш аккаунт подтверждён администрацией',
        )
        messages.success(request, f'{contractor.display_name} допущен к объектам.')
        return redirect('contractor_moderation')


class ContractorRejectView(AdminRequiredMixin, View):
    def post(self, request, pk):
        contractor = get_object_or_404(User, pk=pk, role=User.Role.CONTRACTOR)
        reason = (request.POST.get('reason') or '').strip()
        if not reason:
            messages.error(request, 'Укажите причину отказа.')
            return redirect('contractor_moderation')
        contractor.is_active = False
        contractor.save(update_fields=['is_active'])
        Notification.objects.create(
            user=contractor,
            notification_type=Notification.NotificationType.STATUS_CHANGED,
            title='Аккаунт отклонён',
            message=f'Ваш аккаунт отклонён администрацией. Причина: {reason}',
        )
        messages.success(request, f'{contractor.display_name} заблокирован.')
        return redirect('contractor_moderation')
