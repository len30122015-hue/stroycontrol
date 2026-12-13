"""Views приложения projects: карта и API проектов."""
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db.models import Avg, Q
from django.http import JsonResponse
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.generic import TemplateView

from .models import Notification, Project, Stage, Task

User = get_user_model()


class MapView(LoginRequiredMixin, TemplateView):
    """Полноэкранная карта объектов для авторизованных пользователей."""

    template_name = 'projects/map.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['project_statuses'] = Project.Status.choices
        context['contractors'] = (
            User.objects.filter(role=User.Role.CONTRACTOR)
            .order_by('last_name', 'first_name', 'username')
        )
        context['initial_q'] = self.request.GET.get('q', '')
        context['city_name'] = settings.CITY_NAME
        context['map_center_lat'] = settings.MAP_CENTER_LAT
        context['map_center_lng'] = settings.MAP_CENTER_LNG
        return context


@method_decorator(ensure_csrf_cookie, name='dispatch')
class PublicMapView(TemplateView):
    """Публичная карта для гостей: без авторизации, шаблон base_public."""

    template_name = 'projects/public_map.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['city_name'] = settings.CITY_NAME
        context['map_center_lat'] = settings.MAP_CENTER_LAT
        context['map_center_lng'] = settings.MAP_CENTER_LNG
        return context


class ProjectListAPI(LoginRequiredMixin, View):
    """JSON-список проектов с учётом роли и фильтров."""

    def get(self, request, *args, **kwargs):
        user = request.user
        qs = Project.objects.select_related('contractor').annotate(
            progress=Avg('stages__actual_progress'),
        )

        if user.role == User.Role.ADMIN or user.is_superuser:
            pass
        elif user.role == User.Role.CONTRACTOR:
            qs = qs.filter(contractor=user)
        elif user.role == User.Role.WORKER:
            project_ids = Task.objects.filter(
                assigned_to=user,
            ).values_list('project_id', flat=True)
            qs = qs.filter(id__in=project_ids)
        else:
            qs = qs.none()

        status = request.GET.get('status', '').strip()
        contractor = request.GET.get('contractor', '').strip()
        q = request.GET.get('q', '').strip()

        if status:
            qs = qs.filter(status=status)
        if contractor:
            qs = qs.filter(contractor_id=contractor)
        if q:
            qs = qs.filter(
                Q(name__icontains=q) | Q(address__icontains=q)
            )

        qs = qs.order_by('name')

        projects = list(qs.prefetch_related('stages'))
        data = []
        for project in projects:
            stages = list(project.stages.all())
            progress = project.progress
            if progress is None:
                progress = 0
            else:
                progress = round(float(progress))

            has_delayed = any(s.status == Stage.Status.DELAYED for s in stages)
            lag = 0
            if stages:
                lag = max(
                    (s.planned_progress - s.actual_progress) for s in stages
                )

            contractor_name = ''
            if project.contractor_id:
                contractor_name = (
                    project.contractor.display_name
                    or project.contractor.get_full_name()
                    or project.contractor.username
                )

            data.append({
                'id': project.id,
                'name': project.name,
                'address': project.address,
                'latitude': project.latitude,
                'longitude': project.longitude,
                'status': project.status,
                'status_display': project.get_status_display(),
                'contractor_name': contractor_name,
                'progress': progress,
                'has_delayed_stages': has_delayed,
                'lag': lag,
            })

        return JsonResponse(data, safe=False)


class NotificationMarkReadAPI(LoginRequiredMixin, View):
    """Пометить уведомление прочитанным."""

    def post(self, request, pk, *args, **kwargs):
        updated = Notification.objects.filter(
            pk=pk, user=request.user, is_read=False,
        ).update(is_read=True)
        return JsonResponse({'ok': True, 'updated': bool(updated)})
