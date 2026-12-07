from django.urls import path

from . import views

urlpatterns = [
    path("auth/otp/request", views.OtpRequestView.as_view()),
    path("auth/otp/verify", views.OtpVerifyView.as_view()),
    path("auth/staff/login", views.StaffLoginView.as_view()),
    path("auth/staff/mfa", views.StaffMfaView.as_view()),
    path("auth/refresh", views.RefreshView.as_view()),
    path("auth/logout", views.LogoutView.as_view()),
    path("me", views.MeView.as_view()),
]
