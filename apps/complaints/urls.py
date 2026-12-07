from django.urls import path

from . import views

urlpatterns = [
    path("complaints", views.ComplaintSubmitView.as_view()),
    path("complaints/mine", views.MyComplaintsView.as_view()),
    path("complaints/<str:reference>", views.ComplaintTrackView.as_view()),
    path("complaints/<str:reference>/response", views.ComplaintRespondView.as_view()),
    path("complaints/<str:reference>/appeal", views.ComplaintAppealView.as_view()),
    path("staff/complaints", views.StaffQueueView.as_view()),
    path("staff/complaints/<uuid:complaint_id>", views.StaffDetailView.as_view()),
    path("staff/complaints/<uuid:complaint_id>/triage", views.StaffTriageView.as_view()),
    path("staff/complaints/<uuid:complaint_id>/start", views.StaffStartView.as_view()),
    path("staff/complaints/<uuid:complaint_id>/request-info", views.StaffRequestInfoView.as_view()),
    path("staff/complaints/<uuid:complaint_id>/note", views.StaffNoteView.as_view()),
    path("staff/complaints/<uuid:complaint_id>/decision", views.StaffDecisionView.as_view()),
    path("staff/complaints/<uuid:complaint_id>/evidence/<uuid:document_id>/content", views.StaffEvidenceView.as_view()),
    path("staff/appeals", views.StaffAppealListView.as_view()),
    path("staff/appeals/<uuid:appeal_id>/decision", views.StaffAppealDecisionView.as_view()),
]
