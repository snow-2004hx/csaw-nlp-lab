from django.conf import settings
from django.db import models
from django.urls import reverse
from django.utils import timezone

from csaw_web.validators import validate_image_size


class Event(models.Model):
    """青年活动报名：对标高校第二课堂的活动发布与报名记录。

    说明：本模块只记录活动积分数值，不自动结算积分；积分审核、统计、
    公示仍由组织部按《会员积分管理办法》执行。
    """

    CATEGORY_CHOICES = [
        ("volunteer", "志愿公益"),
        ("thought", "思想素养"),
        ("arts", "文艺素养"),
        ("health", "身心健康"),
        ("hometown", "情系家乡"),
    ]
    CATEGORY_MAP = dict(CATEGORY_CHOICES)

    # 状态为按时间派生，不落库：未开始 → 报名中 → 报名已截止 → 进行中 → 活动已结束
    STATUS_PENDING = "pending"
    STATUS_OPEN = "signup_open"
    STATUS_CLOSED = "signup_closed"
    STATUS_ONGOING = "ongoing"
    STATUS_ENDED = "ended"
    STATUS_CANCELLED = "cancelled"

    STATUS_LABELS = {
        STATUS_PENDING: "未开始",
        STATUS_OPEN: "报名中",
        STATUS_CLOSED: "报名已截止",
        STATUS_ONGOING: "进行中",
        STATUS_ENDED: "活动已结束",
        STATUS_CANCELLED: "已取消",
    }

    title = models.CharField("活动名称", max_length=120)
    category = models.CharField("活动分类", max_length=16, choices=CATEGORY_CHOICES)
    department = models.CharField("主办部门", max_length=40, help_text="如：志愿服务部")
    cover = models.ImageField(
        "活动封面", upload_to="events/cover/", blank=True, null=True,
        validators=[validate_image_size],
        help_text="建议 750×380 横图、2MB 以内",
    )
    location = models.CharField("活动地点", max_length=120, blank=True, default="")
    summary = models.CharField(
        "活动简介", max_length=200, blank=True, default="",
        help_text="列表卡片上的一句话介绍",
    )
    content = models.TextField("活动详情", blank=True, default="", help_text="支持换行分段")
    quota = models.PositiveIntegerField(
        "名额", null=True, blank=True,
        help_text="留空表示不限名额",
    )
    points = models.PositiveIntegerField(
        "活动积分", default=0,
        help_text="仅记录本活动对应的积分数值，报名/签到不会自动结算积分",
    )
    checkin_enabled = models.BooleanField("开启签到", default=True)
    signup_start = models.DateTimeField("报名开始时间", default=timezone.now)
    signup_end = models.DateTimeField("报名截止时间")
    start_at = models.DateTimeField("活动开始时间")
    end_at = models.DateTimeField("活动结束时间")
    is_cancelled = models.BooleanField("取消活动", default=False)
    is_published = models.BooleanField("发布", default=True, help_text="取消勾选则前台不可见")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name="发布人",
        null=True, blank=True, on_delete=models.SET_NULL,
    )
    created_at = models.DateTimeField("发布时间", auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "青年活动"
        verbose_name_plural = "青年活动"
        indexes = [
            models.Index(
                fields=["is_published", "category", "-created_at"],
                name="events_pub_cat_idx",
            ),
        ]

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        return reverse("events:detail", args=[self.pk])

    @property
    def category_label(self):
        return self.CATEGORY_MAP.get(self.category, self.category)

    @property
    def enrolled_count(self):
        return self.enrollments.count()

    @property
    def spots_left(self):
        """剩余名额；不限名额时返回 None。"""
        if self.quota is None:
            return None
        return max(0, self.quota - self.enrolled_count)

    @property
    def is_full(self):
        return self.quota is not None and self.enrolled_count >= self.quota

    @property
    def status(self):
        now = timezone.localtime()
        if self.is_cancelled:
            return self.STATUS_CANCELLED
        if now < self.signup_start:
            return self.STATUS_PENDING
        if now <= self.signup_end:
            return self.STATUS_OPEN
        if now < self.start_at:
            return self.STATUS_CLOSED
        if now <= self.end_at:
            return self.STATUS_ONGOING
        return self.STATUS_ENDED

    @property
    def status_label(self):
        return self.STATUS_LABELS[self.status]

    @property
    def can_signup(self):
        """前台是否还允许报名：已发布、未取消、处于报名中、名额未满。"""
        return (
            self.is_published
            and not self.is_cancelled
            and self.status == self.STATUS_OPEN
            and not self.is_full
        )


class Enrollment(models.Model):
    """报名记录：绑定会员编号，姓名做快照留存。"""

    event = models.ForeignKey(
        Event, verbose_name="活动", related_name="enrollments", on_delete=models.CASCADE,
    )
    member_no = models.CharField("会员编号", max_length=32, db_index=True)
    name = models.CharField("姓名", max_length=20)
    phone = models.CharField("手机号", max_length=11, blank=True, default="")
    note = models.CharField("备注", max_length=200, blank=True, default="")
    checked_in = models.BooleanField("已签到", default=False)
    enrolled_at = models.DateTimeField("报名时间", auto_now_add=True)

    class Meta:
        ordering = ["-enrolled_at"]
        verbose_name = "报名记录"
        verbose_name_plural = "报名记录"
        # 同一会员（编号）对同一活动只能报名一次
        constraints = [
            models.UniqueConstraint(
                fields=["event", "member_no"], name="events_enrollment_once",
            ),
        ]
        indexes = [
            models.Index(fields=["event", "checked_in"]),
        ]

    def __str__(self):
        return f"{self.name}（{self.member_no}）· {self.event.title}"

    def save(self, *args, **kwargs):
        self.member_no = (self.member_no or "").strip().lower()
        self.name = (self.name or "").strip()
        super().save(*args, **kwargs)
