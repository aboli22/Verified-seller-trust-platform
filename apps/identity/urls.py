from django.urls import path

from . import views

urlpatterns = [
    path("persons/me", views.PersonMeView.as_view()),
    path("persons/me/identity", views.IdentityView.as_view()),
    path("documents", views.DocumentView.as_view()),
    path("verifications/liveness-challenge", views.LivenessView.as_view()),
    path("verifications", views.VerificationCreateView.as_view()),
    path("verifications/mine", views.VerificationMineView.as_view()),
    path("verifications/<uuid:request_id>", views.VerificationDetailView.as_view()),
    path("verifications/<uuid:request_id>/supplement", views.VerificationSupplementView.as_view()),
    path("staff/verifications", views.StaffVerificationListView.as_view()),
    path("staff/verifications/<uuid:request_id>", views.StaffVerificationDetailView.as_view()),
    path("staff/verifications/<uuid:request_id>/claim", views.StaffVerificationClaimView.as_view()),
    path("staff/verifications/<uuid:request_id>/decision", views.StaffVerificationDecisionView.as_view()),
    path("staff/documents/<uuid:document_id>/content", views.StaffDocumentContentView.as_view()),
]
