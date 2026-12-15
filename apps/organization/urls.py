from django.urls import path

from . import views

app_name = "organization"

urlpatterns = [
    path("", views.index, name="index"),
    path("dept/<slug:slug>/", views.dept_detail, name="dept"),
]
