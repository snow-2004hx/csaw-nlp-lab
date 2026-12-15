from django.urls import path

from . import views

app_name = "nlp"

urlpatterns = [
    path("", views.lab, name="lab"),
    path("api/keywords/", views.api_keywords, name="api_keywords"),
    path("api/search/", views.api_search, name="api_search"),
    path("api/summary/", views.api_summary, name="api_summary"),
]
