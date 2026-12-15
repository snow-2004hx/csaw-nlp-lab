"""模型删除时联动清理磁盘文件。

Django 删除数据库行不会自动删除 FileField 指向的物理文件，这里在附件行被删除
（含申报记录 CASCADE 级联删除附件）时，同步清理对应磁盘文件，避免孤儿材料堆积。
"""
from django.db.models.signals import post_delete
from django.dispatch import receiver

from .models import PointsClaimAttachment


@receiver(post_delete, sender=PointsClaimAttachment)
def remove_attachment_file(sender, instance, **kwargs):
    """申报附件行删除后，删除其指向的磁盘文件。"""
    file_field = instance.file
    if not file_field:
        return
    name = getattr(file_field, "name", "")
    if not name:
        return
    storage = file_field.storage
    if storage.exists(name):
        storage.delete(name)
