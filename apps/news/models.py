from django.db import models
from django.urls import reverse
from django.utils import timezone

from csaw_web.validators import validate_image_size


class NewsArticle(models.Model):
    """资讯要闻：联谊会动态、通知公告与活动回顾。"""

    title = models.CharField("标题", max_length=120)
    summary = models.CharField(
        "摘要", max_length=200, blank=True, default="",
        help_text="列表页展示的简介；留空则自动截取正文前 80 字",
    )
    cover = models.ImageField(
        "封面图", upload_to="news/cover/", blank=True, null=True,
        validators=[validate_image_size],
        help_text="选填，建议 16:9 横图、1600px 宽、2MB 以内，用于列表卡片与文章页头图",
    )
    content = models.TextField("正文")
    published_at = models.DateTimeField("发布时间", default=timezone.now)
    is_pinned = models.BooleanField("置顶", default=False, help_text="置顶文章会排在最前")
    is_published = models.BooleanField("发布", default=True, help_text="取消勾选则前台不可见")

    class Meta:
        ordering = ["-is_pinned", "-published_at"]
        verbose_name = "资讯文章"
        verbose_name_plural = "资讯文章"
        indexes = [
            # 前台列表固定按「置顶 → 发布时间」排序，且只查已发布
            models.Index(
                fields=["is_published", "-is_pinned", "-published_at"],
                name="news_pub_order_idx",
            ),
        ]

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        return reverse("news:detail", args=[self.pk])

    @property
    def display_summary(self):
        if self.summary:
            return self.summary
        text = " ".join(self.content.split())
        return text[:80] + ("…" if len(text) > 80 else "")
