from django.urls import path

from . import views

app_name = "member"

urlpatterns = [
    path("", views.register, name="register"),
    path("success/", views.success, name="success"),
    path("points/", views.points_query, name="points"),
    path("points/policy/", views.points_policy_download, name="points_policy"),
    path("claims/", views.claims, name="claims"),
    path("claims/<int:pk>/edit/", views.claim_edit, name="claim_edit"),
    path("verify/", views.verify, name="verify"),
]
