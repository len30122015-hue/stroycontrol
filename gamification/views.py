"""Профиль рабочего и проверка достижений."""
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.http import JsonResponse
from django.shortcuts import render
from django.views import View

from .models import Badge, BadgeAward, Commendation, WorkerProfile, XPLog
from .utils import check_badges, ensure_default_badges, level_title


class WorkerRequiredMixin(LoginRequiredMixin):
    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and request.user.role != 'WORKER':
            raise PermissionDenied('Профиль достижений доступен рабочему.')
        return super().dispatch(request, *args, **kwargs)


class WorkerProfileView(WorkerRequiredMixin, View):
    template_name = 'gamification/profile.html'

    def get(self, request):
        profile, _created = WorkerProfile.objects.get_or_create(user=request.user)
        badges = list(ensure_default_badges().values())
        extra = list(Badge.objects.exclude(pk__in=[badge.pk for badge in badges]))
        badges.extend(extra)
        owned = set(profile.badges.values_list('pk', flat=True))
        awards = {award.badge_id: award for award in BadgeAward.objects.filter(profile=profile)}
        cards = []
        for badge in badges:
            cards.append({
                'badge': badge,
                'owned': badge.pk in owned,
                'awarded_at': awards.get(badge.pk).awarded_at if badge.pk in awards else None,
            })
        logs = XPLog.objects.filter(user=request.user)
        page = Paginator(logs, 30).get_page(request.GET.get('page'))
        next_xp = profile.xp_for_next_level or 1
        return render(request, self.template_name, {
            'profile': profile,
            'level_name': level_title(profile.level),
            'progress': min(100, round(profile.experience_points / next_xp * 100)) if profile.level < 50 else 100,
            'next_xp': next_xp,
            'cards': cards,
            'owned_count': len(owned),
            'badge_total': len(badges),
            'page_obj': page,
            'commendations': Commendation.objects.filter(worker=request.user).select_related('given_by')[:12],
            'initials': (request.user.display_name or request.user.username)[:1].upper(),
        })


class CheckBadgesAPI(WorkerRequiredMixin, View):
    def post(self, request):
        awarded = check_badges(request.user)
        return JsonResponse({
            'badges': [
                {'name': badge.name, 'xp_reward': badge.xp_reward}
                for badge in awarded
            ],
        })
