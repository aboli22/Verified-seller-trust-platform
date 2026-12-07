from django.urls import path

from . import views

urlpatterns = [
    path("businesses", views.BusinessListCreateView.as_view()),
    path("businesses/<uuid:business_id>", views.BusinessDetailView.as_view()),
    path("businesses/<uuid:business_id>/disclosure", views.BusinessDisclosureView.as_view()),
]
