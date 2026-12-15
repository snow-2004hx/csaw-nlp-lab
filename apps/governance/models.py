import random
import re
from datetime import timedelta

from django.conf import settings
from django.db import models
from django.utils import timezone

# 建议编号前缀与反馈承诺时限
NUMBER_PREFIX = "WDL"
REPLY_WORKDAYS = 3

# 去掉空格、短横、下划线并统一大写：既用于生成可读编号，也用于宽松查询
NUMBER_NOISE_RE = re.compile(r"[\s\-_—－]+")


def add_workdays(day, days=REPLY_WORKDAYS):
    """从 day 起顺延 days 个工作日（跳过周六日）。"""
    current = day
    added = 0
    while added < days:
        current += timedelta(days=1)
        if current.weekday() < 5:
            added += 1
    return current


def normalize_number(raw):
    """把用户输入的建议编号统一成查询用的紧凑形式（WDL202612064821）。"""
    return NUMBER_NOISE_RE.sub("", (raw or "")).strip().upper()


class Suggestion(models.Model):
    """会员通过「共治建议」提交的意见、诉求与反馈。"""

    CATEGORY_CHOICES = [
        ("activity", "活动建议"),
        ("operation", "组织运行"),
        ("resource", "资源对接"),
        ("relation", "成员相处"),
        ("growth", "个人发展"),
        ("other", "其他"),
    ]

    STATUS_CHOICES = [
        ("pending", "待受理"),
        ("processing", "办理中"),
        ("replied", "已答复"),
        ("closed", "已办结"),
    ]

    number = models.CharField(
        "建议编号", max_length=20, unique=True, editable=False,
        help_text="提交后自动生成，形如 WDL20261206-4821",
    )
    number_key = models.CharField(
        "编号检索码", max_length=20, unique=True, editable=False, db_index=True,
        help_text="去掉短横的统一编号，用于宽松查询",
    )
    category = models.CharField("建议类别", max_length=20, choices=CATEGORY_CHOICES, db_index=True)
    content = models.TextField("建议内容")
    contact = models.CharField(
        "联系方式", max_length=50, blank=True, default="",
        help_text="选填，手机号或微信号，便于办理时回访",
    )
    status = models.CharField("办理状态", max_length=20, choices=STATUS_CHOICES, default="pending", db_index=True)
    reply = models.TextField("办理反馈", blank=True, default="", help_text="答复内容会展示在进度查询结果里")
    replied_at = models.DateTimeField("答复时间", null=True, blank=True)
    handler = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name="办理人",
        null=True, blank=True, on_delete=models.SET_NULL,
    )
    due_on = models.DateField("承诺反馈日期", null=True, blank=True, editable=False)
    created_at = models.DateTimeField("提交时间", auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "共治建议"
        verbose_name_plural = "共治建议"
        indexes = [
            models.Index(fields=["status", "created_at"]),
        ]

    def __str__(self):
        return f"{self.number} · {self.get_category_display()}"

    # ---- 编号 ----
    @classmethod
    def generate_number(cls, day=None):
        """WDL + 提交日期（YYYYMMDD）+ 4 位随机数，如 WDL20261206-4821。"""
        day = day or timezone.localdate()
        for _ in range(30):
            tail = f"{random.randint(0, 9999):04d}"
            number = f"{NUMBER_PREFIX}{day:%Y%m%d}-{tail}"
            if not cls.objects.filter(number=number).exists():
                return number
        raise RuntimeError("建议编号生成失败，请稍后重试")

    def save(self, *args, **kwargs):
        today = timezone.localdate()
        if not self.number:
            self.number = self.generate_number(today)
        if not self.number_key:
            self.number_key = normalize_number(self.number)
        if self.due_on is None:
            self.due_on = add_workdays(today)
        self.content = (self.content or "").strip()
        self.contact = (self.contact or "").strip()
        self.reply = (self.reply or "").strip()
        super().save(*args, **kwargs)

    # ---- 进度展示 ----
    @property
    def is_replied(self):
        return bool(self.reply)

    @property
    def is_overdue(self):
        """超过承诺日期仍未答复：前台显示「正在加急办理」。"""
        return not self.is_replied and self.due_on and timezone.localdate() > self.due_on

    @property
    def days_left(self):
        if self.is_replied or not self.due_on:
            return None
        return max((self.due_on - timezone.localdate()).days, 0)

    @property
    def status_tone(self):
        return {
            "pending": "wait",
            "processing": "doing",
            "replied": "done",
            "closed": "done",
        }.get(self.status, "wait")