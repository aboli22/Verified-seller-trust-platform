from django.urls import path

from . import views

urlpatterns = [
    path("businesses/<uuid:business_id>/digital-accounts", views.AccountListCreateView.as_view()),
    path("digital-accounts/<uuid:account_id>/verification", views.VerificationStartView.as_view()),
    path("digital-accounts/<uuid:account_id>/verification/check", views.VerificationCheckView.as_view()),
    path("digital-accounts/<uuid:account_id>/remove", views.AccountRemoveView.as_view()),
    path("disputes", views.DisputeListView.as_view()),
    path("disputes/<uuid:dispute_id>", views.DisputeDetailView.as_view()),
    path("disputes/<uuid:dispute_id>/response", views.DisputeResponseView.as_view()),
    path("staff/channel-checks", views.StaffCheckQueueView.as_view()),
    path("staff/channel-checks/<uuid:challenge_id>/decision", views.StaffCheckDecisionView.as_view()),
    path("staff/disputes", views.StaffDisputeListView.as_view()),
    path("staff/disputes/<uuid:dispute_id>", views.StaffDisputeDetailView.as_view()),
    path("staff/disputes/<uuid:dispute_id>/decision", views.StaffDisputeDecisionView.as_view()),
]
