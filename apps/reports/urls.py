from django.urls import path

from . import views

urlpatterns = [
    path("admin/reports/summary", views.SummaryView.as_view()),
    path("admin/audit-logs", views.AuditLogListView.as_view()),
    path("admin/audit-logs/verify", views.AuditVerifyView.as_view()),
]
