from django.urls import include, path

handler500 = "apps.core.exceptions.server_error"
handler404 = "apps.core.exceptions.not_found"

urlpatterns = [
    path("api/v1/", include("apps.core.urls")),
    path("api/v1/", include("apps.accounts.urls")),
    path("api/v1/", include("apps.identity.urls")),
    path("api/v1/", include("apps.business.urls")),
    path("api/v1/", include("apps.channels.urls")),
    path("api/v1/", include("apps.activity.urls")),
    path("api/v1/", include("apps.notifications.urls")),
    path("api/v1/", include("apps.complaints.urls")),
    path("api/v1/", include("apps.reports.urls")),
    path("api/v1/", include("apps.partners.urls")),
    path("api/v1/", include("apps.adminops.urls")),
]
