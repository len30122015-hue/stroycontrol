"""Корневая маршрутизация «СтройКонтроль»."""
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

from projects.api import project_detail_api, public_projects_api, public_subscribe
from projects.pages import DashboardView, TaskListView
from projects.views import ProjectListAPI, PublicMapView
from users.views import (
    ContractorApproveView,
    ContractorModerationView,
    ContractorRejectView,
    TeamView,
)

admin.site.site_header = 'СтройКонтроль — панель администратора'
admin.site.site_title = 'СтройКонтроль'
admin.site.index_title = 'Управление городскими стройками'

urlpatterns = [
    path('', include('landing.urls')),
    path('dashboard/', DashboardView.as_view(), name='city_dashboard'),
    path('admin/contractors/moderation/', ContractorModerationView.as_view(), name='contractor_moderation'),
    path('admin/contractors/<int:pk>/approve/', ContractorApproveView.as_view(), name='contractor_approve'),
    path('admin/contractors/<int:pk>/reject/', ContractorRejectView.as_view(), name='contractor_reject'),
    path('admin/', admin.site.urls),
    path('users/', include('users.urls')),
    path('team/', TeamView.as_view(), name='team'),
    path('projects/', include('projects.urls')),
    path('reports/', include('reports.urls')),
    path('tasks/', TaskListView.as_view(), name='tasks'),
    path('', include('drawings.urls')),
    path('', include('gamification.urls')),
    path('api/projects/', ProjectListAPI.as_view(), name='api_projects'),
    path('api/projects/<int:pk>/detail/', project_detail_api, name='api_project_detail'),
    path('api/public/projects/', public_projects_api, name='api_public_projects'),
    path('api/public/subscribe/', public_subscribe, name='api_public_subscribe'),
    path('public/map/', PublicMapView.as_view(), name='public_map'),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)