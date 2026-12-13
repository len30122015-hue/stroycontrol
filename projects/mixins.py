"""Доступ к проектам по роли."""
from django.contrib.auth import get_user_model
from django.shortcuts import get_object_or_404

from .models import Project, Task

User = get_user_model()


def accessible_projects(user):
    """Проекты, которые пользователь имеет право видеть."""
    qs = Project.objects.all()
    if not getattr(user, 'is_authenticated', False):
        return qs.none()
    if user.is_superuser or user.role == User.Role.ADMIN:
        return qs
    if user.role == User.Role.CONTRACTOR:
        return qs.filter(contractor=user)
    if user.role == User.Role.WORKER:
        project_ids = Task.objects.filter(assigned_to=user).values('project_id')
        return qs.filter(id__in=project_ids)
    return qs.none()


def can_manage_project(user, project):
    """Редактировать этапы, задачи и чертежи могут админ и подрядчик объекта."""
    if not getattr(user, 'is_authenticated', False):
        return False
    if user.is_superuser or user.role == User.Role.ADMIN:
        return True
    return user.role == User.Role.CONTRACTOR and project.contractor_id == user.id


def can_see_budget(user, project):
    if not getattr(user, 'is_authenticated', False):
        return False
    if user.is_superuser or user.role == User.Role.ADMIN:
        return True
    return project.contractor_id == user.id


def can_create_report(user):
    if not getattr(user, 'is_authenticated', False):
        return False
    return user.role in (User.Role.CONTRACTOR, User.Role.WORKER)


class ProjectAccessMixin:
    """Ограничивает Detail/Form-view проектами, доступными текущей роли."""

    def accessible_projects(self):
        return accessible_projects(self.request.user)

    def get_project(self):
        if not hasattr(self, '_project'):
            self._project = get_object_or_404(
                self.accessible_projects(),
                pk=self.kwargs['pk'],
            )
        return self._project

    def get_queryset(self):
        return self.accessible_projects()
