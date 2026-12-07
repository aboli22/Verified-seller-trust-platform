from django.urls import path

from . import views

urlpatterns = [
    path("activity-ids/<str:identifier>", views.PublicActivityView.as_view()),
    path("activity-ids/<str:identifier>/qr", views.PublicQrView.as_view()),
    path("account-links/<str:token>", views.PublicAccountLinkView.as_view()),
    path("businesses/<uuid:business_id>/activity-id", views.ActivityIdView.as_view()),
    path("businesses/<uuid:business_id>/activity-id/renew", views.ActivityIdRenewView.as_view()),
    path("staff/activity-ids/<str:identifier>", views.StaffActivityDetailView.as_view()),
    path("staff/activity-ids/<str:identifier>/status", views.StaffActivityStatusView.as_view()),
]
