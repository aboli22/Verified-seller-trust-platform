from django.urls import path

from . import views

urlpatterns = [
    path("captcha/challenge", views.CaptchaChallengeView.as_view()),
    path("health", views.HealthView.as_view()),
]
