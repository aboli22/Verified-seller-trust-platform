from django.urls import path

from . import views

urlpatterns = [
    path("partner/activity-ids/<str:identifier>", views.PartnerActivityView.as_view()),
    path("partner/accounts/lookup", views.PartnerAccountLookupView.as_view()),
    path("admin/api-clients", views.AdminClientListCreateView.as_view()),
    path("admin/api-clients/<uuid:client_id>/status", views.AdminClientStatusView.as_view()),
    path("admin/api-clients/<uuid:client_id>/rotate", views.AdminClientRotateView.as_view()),
    path("admin/api-clients/<uuid:client_id>/usage", views.AdminClientUsageView.as_view()),
]
