"""Маршруты projects. Namespace: projects."""
from django.urls import include, path

from .api import project_detail_api
from .pages import (
    DashboardView,
    DrawingCreateView,
    ProjectDetailView,
    ReportCreateView,
    StageCreateView,
    StageDeleteView,
    StageUpdateView,
    TaskCreateView,
)
from .views import MapView, NotificationMarkReadAPI, ProjectListAPI

app_name = 'projects'

urlpatterns = [
    path('', MapView.as_view(), name='map'),
    path('dashboard/', DashboardView.as_view(), name='dashboard'),
    path('api/projects/', ProjectListAPI.as_view(), name='api_projects_list'),
    path('api/projects/<int:pk>/detail/', project_detail_api, name='api_project_detail'),
    path(
        'api/notifications/<int:pk>/read/',
        NotificationMarkReadAPI.as_view(),
        name='api_notification_read',
    ),
    path('<int:pk>/', ProjectDetailView.as_view(), name='detail'),
    path('<int:pk>/stages/add/', StageCreateView.as_view(), name='stage_add'),
    path('<int:pk>/stages/<int:stage_pk>/edit/', StageUpdateView.as_view(), name='stage_edit'),
    path('<int:pk>/stages/<int:stage_pk>/delete/', StageDeleteView.as_view(), name='stage_delete'),
    path('<int:pk>/tasks/add/', TaskCreateView.as_view(), name='task_add'),
    path('<int:pk>/drawings/add/', DrawingCreateView.as_view(), name='drawing_add'),
    path('<int:project_pk>/drawings/', include('drawings.project_urls')),
    path('<int:pk>/reports/add/', ReportCreateView.as_view(), name='report_add'),
]
