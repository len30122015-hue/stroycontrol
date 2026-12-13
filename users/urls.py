"""Маршруты users. Namespace: users."""
from django.urls import path

from . import views

app_name = 'users'

urlpatterns = [
    path('login/', views.LoginView.as_view(), name='login'),
    path('logout/', views.LogoutView.as_view(), name='logout'),
    path('register/', views.RegisterView.as_view(), name='register'),
    path('profile/', views.ProfileView.as_view(), name='profile'),
    path('settings/', views.SettingsView.as_view(), name='settings'),
    path('team/', views.TeamView.as_view(), name='team'),
    path('admin/contractors/moderation/', views.ContractorModerationView.as_view(), name='contractor_moderation'),
    path('admin/contractors/<int:pk>/approve/', views.ContractorApproveView.as_view(), name='contractor_approve'),
    path('admin/contractors/<int:pk>/reject/', views.ContractorRejectView.as_view(), name='contractor_reject'),
]
