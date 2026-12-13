"""Все маршруты чертежей."""
from django.urls import path

from .views import (
    DrawingDeleteView,
    DrawingDetailView,
    DrawingHubView,
    DrawingListView,
    DrawingMarkCreateView,
    DrawingReviewCreateView,
    DrawingUploadView,
    drawing_marks_api,
)

app_name = 'drawings'

urlpatterns = [
    path('projects/<int:project_pk>/drawings/', DrawingListView.as_view(), name='list'),
    path('projects/<int:project_pk>/drawings/upload/', DrawingUploadView.as_view(), name='upload'),
    path('drawings/', DrawingHubView.as_view(), name='hub'),
    path('drawings/<int:pk>/', DrawingDetailView.as_view(), name='detail'),
    path('drawings/<int:pk>/delete/', DrawingDeleteView.as_view(), name='delete'),
    path('drawings/<int:pk>/marks/add/', DrawingMarkCreateView.as_view(), name='mark_add'),
    path('drawings/<int:pk>/review/', DrawingReviewCreateView.as_view(), name='review'),
    path('api/drawings/<int:pk>/marks/', drawing_marks_api, name='marks'),
]
