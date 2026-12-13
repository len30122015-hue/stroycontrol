"""Маршруты публичного лендинга. Namespace: landing."""
from django.urls import path

from core.views import LandingView

app_name = 'landing'

urlpatterns = [
    path('', LandingView.as_view(), name='home'),
]