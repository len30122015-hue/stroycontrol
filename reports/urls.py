"""Маршруты отчётов, выработки и табелей."""
from django.urls import path

from .views import (
    DailyReportCreateView,
    DailyReportDeleteView,
    DailyReportListView,
    DailyReportUpdateView,
    TimesheetCurrentView,
    TimesheetView,
    WorkRecordApproveView,
    WorkRecordCreateView,
    WorkRecordListView,
)

app_name = 'reports'

urlpatterns = [
    path('', DailyReportListView.as_view(), name='index'),
    path('create/', DailyReportCreateView.as_view(), name='create'),
    path('<int:pk>/edit/', DailyReportUpdateView.as_view(), name='edit'),
    path('<int:pk>/delete/', DailyReportDeleteView.as_view(), name='delete'),
    path('work-records/', WorkRecordListView.as_view(), name='work_records'),
    path('work-records/create/', WorkRecordCreateView.as_view(), name='work_record_create'),
    path('work-records/<int:pk>/approve/', WorkRecordApproveView.as_view(), name='work_record_approve'),
    path('timesheet/', TimesheetCurrentView.as_view(), name='timesheet_current'),
    path('timesheet/<int:year>/<int:month>/', TimesheetView.as_view(), name='timesheet'),
]
