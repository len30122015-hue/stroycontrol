"""Список и загрузка чертежей внутри проекта."""
from django.urls import path

from .views import DrawingListView, DrawingUploadView

urlpatterns = [
    path('', DrawingListView.as_view(), name='drawing_list'),
    path('upload/', DrawingUploadView.as_view(), name='drawing_upload'),
]
