from django.urls import path

from . import views

app_name = "gallery"

urlpatterns = [
    path("", views.gallery_index, name="index"),
    path("<int:pk>/", views.photo_detail, name="detail"),
    path("like/post/<int:pk>/", views.like_post, name="like_post"),
    path("like/comment/<int:comment_id>/", views.like_comment, name="like_comment"),
    # 万能墙
    path("wall/", views.wall_index, name="wall_index"),
    path("wall/new/", views.wall_new, name="wall_new"),
    path("wall/<int:pk>/", views.wall_detail, name="wall_detail"),
    path("wall/like/post/<int:pk>/", views.wall_like_post, name="wall_like_post"),
    path("wall/like/comment/<int:comment_id>/", views.wall_like_comment, name="wall_like_comment"),
    path("wall/delete/post/<int:pk>/", views.wall_delete_post, name="wall_delete_post"),
    path("wall/delete/comment/<int:comment_id>/", views.wall_delete_comment, name="wall_delete_comment"),
]
