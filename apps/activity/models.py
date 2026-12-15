from django.db import models
from django.urls import reverse
from django.utils import timezone

from csaw_web.validators import validate_image_size


class Activity(models.Model):
    """活动风采：实践活动、志愿项目与返乡活动的记录与预告。"""

    title = models.CharField("活动名称", max_length=120)
    cover = models.ImageField(
        "封面图", upload_to="activity/cover/", blank=True, null=True,
        validators=[validate_image_size],
        help_text="选填，建议 4:3 或 16:9 横图、1600px 宽、2MB 以内",
    )
    start_date = models.DateField("活动日期", default=timezone.localdate)
    location = models.CharField("活动地点", max_length=120, blank=True, default="")
    summary = models.CharField(
        "活动简介", max_length=200, blank=True, default="",
        help_text="卡片上的一句话介绍",
    )
    content = models.TextField("活动详情", blank=True, default="", help_text="选填，支持换行分段")
    is_published = models.BooleanField("发布", default=True)
    created_at = models.DateTimeField("创建时间", auto_now_add=True)

    class Meta:
        ordering = ["-start_date", "-id"]
        verbose_name = "活动"
        verbose_name_plural = "活动"
        indexes = [
            models.Index(
                fields=["is_published", "-start_date"],
                name="activity_pub_date_idx",
            ),
        ]

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        return reverse("activity:detail", args=[self.pk])
