"""主帖删除时联动清理图片、封面与视频磁盘文件。

Django 删除数据库行不会自动删除 FileField 指向的物理文件，这里在主帖被删除时，
同步清理其图片、封面图与视频，避免孤儿文件堆积占用磁盘。
"""
from django.db.models.signals import post_delete
from django.dispatch import receiver

from .models import SceneryPhoto, WallPost


def _delete_file(field):
    if not field:
        return
    name = getattr(field, "name", "")
    if not name:
        return
    storage = field.storage
    if storage.exists(name):
        storage.delete(name)


@receiver(post_delete, sender=SceneryPhoto)
def remove_photo_files(sender, instance, **kwargs):
    _delete_file(instance.image)
    _delete_file(instance.cover)
    _delete_file(instance.video)


@receiver(post_delete, sender=WallPost)
def remove_wall_post_files(sender, instance, **kwargs):
    _delete_file(instance.image)
    _delete_file(instance.cover)
    _delete_file(instance.video)
