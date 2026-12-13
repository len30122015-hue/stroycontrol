from django.urls import path

from .views import CheckBadgesAPI, WorkerProfileView

app_name = 'gamification'

urlpatterns = [
    path('profile/', WorkerProfileView.as_view(), name='profile'),
    path('api/gamification/check-badges/', CheckBadgesAPI.as_view(), name='check_badges'),
]
