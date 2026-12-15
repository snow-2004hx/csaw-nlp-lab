import random
from datetime import date

from django.conf import settings
from django.db import models
from django.utils import timezone

from csaw_web.validators import validate_image_size


class MemberRegistration(models.Model):
    """会员信息登记表单提交记录。"""

    GENDER_CHOICES = [
        ("male", "男"),
        ("female", "女"),
    ]

    POLITICAL_CHOICES = [
        ("party", "中共党员"),
        ("probationary", "中共预备党员"),
        ("league", "共青团员"),
        ("mass", "群众"),
        ("other", "民主党派/其他"),
    ]

    JOIN_CHOICES = [
        ("yes", "是"),
        ("no", "否"),
    ]

    STATUS_CHOICES = [
        ("active", "在籍"),
        ("graduated", "已毕业"),
        ("resigned", "退会"),
        ("inactive", "其他"),
    ]

    name = models.CharField("姓名", max_length=20)
    gender = models.CharField("性别", max_length=10, choices=GENDER_CHOICES)
    town = models.CharField("镇街", max_length=30, help_text="所在镇/街道")
    phone = models.CharField("手机号", max_length=11, unique=True)
    school = models.CharField("学校", max_length=100)
    major_grade = models.CharField("专业年级", max_length=100, help_text="如：计算机科学与技术 本科2025级")
    graduation_year = models.PositiveIntegerField("毕业年份")
    political = models.CharField("政治面貌", max_length=20, choices=POLITICAL_CHOICES)
    specialty = models.CharField("特长", max_length=200, blank=True, default="", help_text="选填")
    join_return = models.CharField("是否参加返乡活动", max_length=10, choices=JOIN_CHOICES)
    # 会员编号由组织部分配、后台维护；公开登记表单不采集。wdl 后接随机数，统一小写，如 wdl11111。
    member_no = models.CharField(
        "会员编号", max_length=32, unique=True, blank=True, null=True, db_index=True,
        help_text="如 wdl11111，统一小写；由组织部分配，留空表示尚未编号",
    )
    status = models.CharField(
        "会籍状态", max_length=12, choices=STATUS_CHOICES, default="active",
        help_text="仅「在籍」会员可报名活动；已毕业/退会等不参与报名核验",
    )
    created_at = models.DateTimeField("提交时间", auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "会员登记信息"
        verbose_name_plural = "会员登记信息"

    def __str__(self):
        return f"{self.name} · {self.school}"

    def save(self, *args, **kwargs):
        if self.member_no:
            self.member_no = self.member_no.strip().lower() or None
        super().save(*args, **kwargs)


class PointsRecord(models.Model):
    """会员积分流水（依据《会员积分管理办法》按版块录入）。"""

    SECTION_CHOICES = [
        ("thought", "思想素养"),
        ("volunteer", "志愿公益"),
        ("arts", "文艺素养"),
        ("health", "身心健康"),
        ("hometown", "情系家乡"),
        ("discipline", "行为规范"),
    ]

    # 正文第五条规定五个加分版块，行为规范单独作为扣分版块展示
    SCORE_SECTIONS = ["thought", "volunteer", "arts", "health", "hometown"]

    member_no = models.CharField(
        "会员编号", max_length=32, db_index=True, help_text="如 wdl11111"
    )
    name = models.CharField("姓名", max_length=20, db_index=True)
    section = models.CharField("所属版块", max_length=20, choices=SECTION_CHOICES)
    item = models.CharField(
        "加分/扣分事项", max_length=120,
        help_text="如：报名参与返家乡实践活动、体育类活动一等奖",
    )
    points = models.IntegerField("分值", help_text="加分填正数，扣分填负数")
    happened_on = models.DateField("发生日期", default=timezone.localdate)
    note = models.CharField("备注", max_length=120, blank=True, default="",
                            help_text="选填，如活动名称、时长说明")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name="录入人",
        null=True, blank=True, on_delete=models.SET_NULL,
    )
    created_at = models.DateTimeField("录入时间", auto_now_add=True)

    class Meta:
        ordering = ["-happened_on", "-id"]
        verbose_name = "会员积分记录"
        verbose_name_plural = "会员积分记录"
        indexes = [
            models.Index(fields=["member_no", "happened_on"]),
        ]

    def __str__(self):
        sign = "+" if self.points >= 0 else ""
        return f"{self.name}（{self.member_no}）· {self.get_section_display()} {sign}{self.points}"

    # ---- 积分周期：每年 9 月 1 日至次年 8 月 31 日，9 月 1 日清零重计 ----
    @staticmethod
    def cycle_start_year(day):
        return day.year if day.month >= 9 else day.year - 1

    @property
    def cycle_start(self):
        year = self.cycle_start_year(self.happened_on)
        return date(year, 9, 1)

    @property
    def cycle_label(self):
        year = self.cycle_start_year(self.happened_on)
        return f"{year}-{year + 1} 学年"

    def save(self, *args, **kwargs):
        self.member_no = (self.member_no or "").strip().lower()
        self.name = (self.name or "").strip()
        super().save(*args, **kwargs)


# ===================== 积分申报（需人工核验的加分项） =====================

# 加分类型：(键, 标签, 内置默认分值, 归属版块, 规则说明)
# 版块键与 PointsRecord.SECTION_CHOICES 一致；分值为默认值，审核时可微调。
CLAIM_TYPES = [
    ("honor_activity", "会内活动获评优秀", 3, "thought", "在会内活动中获评优秀，基础分上 +3 分"),
    ("honor_return", "返家乡实践获评优秀参与者", 3, "hometown", "返家乡实践获评优秀参与者，额外 +3 分"),
    ("contest_first", "文体赛事一等奖", 6, "arts", "文体赛事一等奖，6 分"),
    ("contest_second", "文体赛事二等奖", 4, "arts", "文体赛事二等奖，4 分"),
    ("contest_third", "文体赛事三等奖", 2, "arts", "文体赛事三等奖，2 分"),
    ("art_cast", "大型文艺活动演职人员", 5, "arts", "大型文艺活动演职人员，额外 +5 分"),
    ("sports_staff", "大型体育活动工作人员", 5, "health", "大型体育活动工作人员，额外 +5 分"),
    ("return_days", "返家乡实践单次/累计满15天", 5, "hometown", "返家乡实践单次或累计满 15 天，额外 +5 分"),
    ("cadre", "会员干部/干事任职", 3, "thought", "会员干部/干事任职，3 分/年"),
    ("leader", "部门负责人及以上任职", 4, "thought", "部门负责人及以上任职，4 分/年"),
    ("cadre_coord", "干部承担返家乡组织协调任务", 5, "hometown", "干部承担返家乡组织协调任务，额外 +5 分"),
]

CLAIM_TYPE_CHOICES = [(key, label) for key, label, _, _, _ in CLAIM_TYPES]
CLAIM_TYPE_MAP = {
    key: {"label": label, "points": pts, "section": section, "desc": desc}
    for key, label, pts, section, desc in CLAIM_TYPES
}

CLAIM_STATUS = [
    ("pending", "待审核"),
    ("approved", "已通过"),
    ("rejected", "已驳回"),
]

CLAIM_NUMBER_PREFIX = "WDL"

# 证明材料允许的扩展名与单文件上限
CLAIM_FILE_EXT = {".jpg", ".jpeg", ".png", ".pdf"}
CLAIM_FILE_MAX_MB = 2
CLAIM_FILE_MAX_COUNT = 3


class PointsClaim(models.Model):
    """会员提交的加分申报：材料经组织部人工核验，通过后才计入积分流水。"""

    number = models.CharField(
        "申报编号", max_length=20, unique=True, editable=False, db_index=True,
        help_text="提交后自动生成，形如 WDL20261207-4821",
    )
    member_no = models.CharField("会员编号", max_length=32, db_index=True)
    name = models.CharField("姓名", max_length=20, db_index=True)
    claim_type = models.CharField("加分类型", max_length=20, choices=CLAIM_TYPE_CHOICES, db_index=True)
    item = models.CharField("活动/事项名称", max_length=120, help_text="具体活动名、赛事名或任职岗位")
    happened_on = models.DateField("发生日期", help_text="活动举办、获奖或任职的日期")
    note = models.CharField("补充说明", max_length=200, blank=True, default="", help_text="选填")
    status = models.CharField("审核状态", max_length=12, choices=CLAIM_STATUS, default="pending", db_index=True)
    review_note = models.TextField("审核意见/驳回原因", blank=True, default="")
    award_points = models.PositiveIntegerField("确认分值", default=0, help_text="审核通过时计入的分值，默认取类型内置分值，可微调")
    section = models.CharField("归属版块", max_length=20, choices=PointsRecord.SECTION_CHOICES, blank=True, default="")
    linked_record = models.OneToOneField(
        PointsRecord, verbose_name="关联积分明细", null=True, blank=True,
        on_delete=models.SET_NULL, related_name="claim_link",
        help_text="审核通过后自动生成的积分流水，便于溯源",
    )
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name="审核人",
        null=True, blank=True, on_delete=models.SET_NULL,
    )
    reviewed_at = models.DateTimeField("审核时间", null=True, blank=True)
    created_at = models.DateTimeField("提交时间", auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "积分申报"
        verbose_name_plural = "积分申报"
        indexes = [models.Index(fields=["status", "created_at"])]

    def __str__(self):
        return f"{self.number} · {self.name}（{self.member_no}）"

    @property
    def type_info(self):
        return CLAIM_TYPE_MAP.get(self.claim_type, {})

    @property
    def type_label(self):
        return self.type_info.get("label", self.claim_type)

    @property
    def type_desc(self):
        return self.type_info.get("desc", "")

    @classmethod
    def generate_number(cls, day=None):
        """WDL + 提交日期（YYYYMMDD）+ 4 位随机数，如 WDL20261207-4821。"""
        day = day or timezone.localdate()
        for _ in range(30):
            tail = f"{random.randint(0, 9999):04d}"
            number = f"{CLAIM_NUMBER_PREFIX}{day:%Y%m%d}-{tail}"
            if not cls.objects.filter(number=number).exists():
                return number
        raise RuntimeError("申报编号生成失败，请稍后重试")

    def save(self, *args, **kwargs):
        if not self.number:
            self.number = self.generate_number()
        self.member_no = (self.member_no or "").strip().lower()
        self.name = (self.name or "").strip()
        self.item = (self.item or "").strip()
        self.note = (self.note or "").strip()
        if not self.section and self.claim_type in CLAIM_TYPE_MAP:
            self.section = CLAIM_TYPE_MAP[self.claim_type]["section"]
        if not self.award_points and self.claim_type in CLAIM_TYPE_MAP:
            self.award_points = CLAIM_TYPE_MAP[self.claim_type]["points"]
        super().save(*args, **kwargs)


class PointsClaimAttachment(models.Model):
    """申报证明材料：证书、聘书、实践证明等，最多 3 份。"""

    claim = models.ForeignKey(
        PointsClaim, verbose_name="所属申报", related_name="attachments", on_delete=models.CASCADE,
    )
    file = models.FileField("证明材料", upload_to="claims/")
    original_name = models.CharField("原始文件名", max_length=200, blank=True, default="")
    uploaded_at = models.DateTimeField("上传时间", auto_now_add=True)

    class Meta:
        verbose_name = "申报材料"
        verbose_name_plural = "申报材料"

    def __str__(self):
        return self.original_name or self.file.name

    def save(self, *args, **kwargs):
        if not self.original_name and self.file:
            self.original_name = self.file.name
        super().save(*args, **kwargs)


# ===================== 万能墙实名认证 =====================

VERIFY_STATUS_PENDING = "pending"
VERIFY_STATUS_APPROVED = "approved"
VERIFY_STATUS_REJECTED = "rejected"

VERIFY_STATUS_CHOICES = [
    (VERIFY_STATUS_PENDING, "待审核"),
    (VERIFY_STATUS_APPROVED, "已认证"),
    (VERIFY_STATUS_REJECTED, "未通过"),
]


class MemberVerification(models.Model):
    """万能墙实名认证：姓名 + 会员编号核对台账，学信网截图经后台审核通过后方可发帖。"""

    member_no = models.CharField("会员编号", max_length=32, unique=True, db_index=True)
    name = models.CharField("姓名", max_length=20)
    screenshot = models.ImageField(
        "学信网截图", upload_to="verify/",
        validators=[validate_image_size],
        help_text="请上传能看清姓名、学校、专业与在读状态的学信网截图，2MB 以内",
    )
    status = models.CharField(
        "认证状态", max_length=12, choices=VERIFY_STATUS_CHOICES,
        default=VERIFY_STATUS_PENDING, db_index=True,
    )
    review_note = models.TextField("审核意见/驳回原因", blank=True, default="")
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name="审核人",
        null=True, blank=True, on_delete=models.SET_NULL,
    )
    reviewed_at = models.DateTimeField("审核时间", null=True, blank=True)
    created_at = models.DateTimeField("提交时间", auto_now_add=True)
    updated_at = models.DateTimeField("更新时间", auto_now=True)

    class Meta:
        ordering = ["-updated_at"]
        verbose_name = "墙友认证"
        verbose_name_plural = "墙友认证"

    def __str__(self):
        return f"{self.name}（{self.member_no}）· {self.get_status_display()}"

    def save(self, *args, **kwargs):
        if self.member_no:
            self.member_no = self.member_no.strip().lower()
        self.name = (self.name or "").strip()
        super().save(*args, **kwargs)

    @classmethod
    def is_approved(cls, member_no):
        """该会员编号是否已通过实名认证。"""
        if not member_no:
            return False
        return cls.objects.filter(
            member_no__iexact=member_no, status=VERIFY_STATUS_APPROVED,
        ).exists()
