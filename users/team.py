"""Команда прораба: рабочие, которых он добавил, и те, кто уже занят на его объектах."""
from django.contrib.auth import get_user_model
from django.db.models import Q

User = get_user_model()


def team_workers(contractor):
    from projects.models import Task

    assigned = Task.objects.filter(
        project__contractor=contractor,
        assigned_to__role=User.Role.WORKER,
    ).values('assigned_to_id')
    return (
        User.objects.filter(role=User.Role.WORKER)
        .filter(
            Q(employer=contractor)
            | Q(pk__in=assigned)
            | Q(work_records__project__contractor=contractor)
        )
        .distinct()
        .order_by('last_name', 'first_name', 'username')
    )


def can_view_profile(viewer, profile_user):
    if viewer.pk == profile_user.pk or viewer.is_superuser or viewer.is_city_admin:
        return True
    return (
        viewer.is_contractor
        and profile_user.is_worker
        and profile_user.employer_id == viewer.pk
    )
