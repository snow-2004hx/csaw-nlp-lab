from django.apps import AppConfig


class GalleryConfig(AppConfig):
    name = "apps.gallery"
    verbose_name = "乡愁"

    def ready(self):
        # 注册主帖删除时清理图片 / 封面 / 视频磁盘文件的信号
        from . import signals  # noqa: F401
