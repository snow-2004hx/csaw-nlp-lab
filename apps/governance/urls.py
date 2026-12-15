from django.urls import path

from . import views

app_name = "governance"

urlpatterns = [
    path("", views.index, name="index"),
    path("new/", views.create, name="create"),
    path("success/", views.success, name="success"),
]