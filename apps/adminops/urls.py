from django.urls import path

from . import views

urlpatterns = [
    path("admin/users", views.UserListView.as_view()),
    path("admin/users/<uuid:user_id>/status", views.UserStatusView.as_view()),
    path("admin/users/<uuid:user_id>/roles", views.UserRoleView.as_view()),
    path("admin/users/<uuid:user_id>/sessions/revoke", views.UserSessionsRevokeView.as_view()),
]
