import re

from django.core.exceptions import ValidationError
from django.db import models
from django.urls import reverse
from django.utils import timezone

from csaw_web.validators import validate_image_size, validate_video

# 「专业年级」自由文本中的学历年级起始词，命中后其后内容视为学历年级、不参与前台展示
_GRADE_START_RE = re.compile(r"(本科|专科|大专|高职|硕士|博士|研究生)")

# 专业年级里的无意义占位词，前台一律视为留空，不单独展示
_BLANK_PLACEHOLDERS = {"无", "暂无", "未知", "/", "-", "--", "无专业", "无年级", "none", "null"}

# 性别码到前台中文展示
_GENDER_DISPLAY = {"male": "男", "female": "女"}


class SceneryPhoto(models.Model):
    """乡愁：用于展示武隆自然风光、人文街景与活动现场摄影。"""

    CATEGORY_YOUTH = "youth"
    CATEGORY_BEHIND = "behind"
    CATEGORY_GROW = "grow"
    CATEGORY_VOICE = "voice"
    CATEGORY_CHOICES = [
        (CATEGORY_YOUTH, "闪光青年"),
        (CATEGORY_BEHIND, "幕后花絮"),
        (CATEGORY_GROW, "携手成长"),
        (CATEGORY_VOICE, "乡音随笔"),
    ]

    # 各分类跟帖区文案：空态引导句 + 输入框占位提示，避免随笔口吻套用到其他板块
    COMMENT_HINTS = {
        CATEGORY_YOUTH: {
            "empty": "还没有留言，来为这些闪光青年留句话吧。",
            "placeholder": "写下对闪光青年的印象（仅文字与表情，不支持图片）",
        },
        CATEGORY_BEHIND: {
            "empty": "还没有留言，聊聊镜头背后的幕后故事吧。",
            "placeholder": "聊聊镜头背后的故事（仅文字与表情，不支持图片）",
        },
        CATEGORY_GROW: {
            "empty": "还没有留言，说说携手成长路上的感悟吧。",
            "placeholder": "说说携手成长的感悟（仅文字与表情，不支持图片）",
        },
        CATEGORY_VOICE: {
            "empty": "还没有留言，来分享你的乡愁回忆吧。",
            "placeholder": "写下你的乡愁回忆（仅文字与表情，不支持图片）",
        },
    }

    def comment_hint(self, key):
        """取当前分类对应的跟帖文案，缺省回退到乡音随笔。"""
        return self.COMMENT_HINTS.get(self.category, self.COMMENT_HINTS[self.CATEGORY_VOICE])[key]

    title = models.CharField("标题", max_length=60, blank=True, default="")
    category = models.CharField(
        "分类", max_length=12, choices=CATEGORY_CHOICES,
        default=CATEGORY_VOICE, db_index=True,
        help_text="前台按分类筛选展示",
    )
    image = models.ImageField(
        "图片", upload_to="gallery/scenery/", blank=True, default="",
        validators=[validate_image_size],
        help_text="图片帖必填；建议长边 1600px、2MB 以内，前台按 16:9 裁切展示",
    )
    video = models.FileField(
        "视频", upload_to="gallery/video/", blank=True, default="",
        validators=[validate_video],
        help_text="视频帖必填；仅 mp4/mov、20MB 以内、15 秒以内，与图片二选一",
    )
    cover = models.ImageField(
        "封面图（视频帖选填）", upload_to="gallery/scenery/", blank=True, default="",
        validators=[validate_image_size],
        help_text="视频帖列表卡片用封面；不传则显示默认视频占位图",
    )
    author = models.CharField("摄影 / 作者", max_length=30, blank=True, default="")
    description = models.CharField(
        "导语 / 图片说明", max_length=300, blank=True, default="",
        help_text="列表卡片与详情页顶部的一句话说明，最多 300 字",
    )
    content = models.TextField(
        "正文（详情页）", blank=True, default="",
        help_text="可写多段，空行分段；留空则详情页只显示导语",
    )
    published_at = models.DateField("发布日期", default=timezone.localdate)
    sort = models.IntegerField("排序", default=0, help_text="数字越小越靠前")
    is_published = models.BooleanField("展示", default=True)

    class Meta:
        ordering = ["sort", "-id"]
        verbose_name = "乡愁照片"
        verbose_name_plural = "乡愁照片"
        indexes = [
            models.Index(
                fields=["is_published", "sort"],
                name="gallery_pub_sort_idx",
            ),
        ]

    def __str__(self):
        return self.title or f"乡愁照片 {self.pk}"

    def get_absolute_url(self):
        return reverse("gallery:detail", args=[self.pk])

    @property
    def category_label(self):
        return self.get_category_display()

    def clean(self):
        """图片与视频二选一：图片帖传图片，视频帖传视频，不能同时也不能都空。"""
        has_image = bool(self.image.name)
        has_video = bool(self.video.name)
        if has_video and has_image:
            raise ValidationError("图片与视频只能选一种：图片帖上传图片，视频帖上传视频。")
        if not has_image and not has_video:
            raise ValidationError("请上传图片或视频，至少选择一种。")

    @property
    def is_video(self):
        return bool(self.video.name)

    @property
    def cover_image(self):
        """列表卡片与 SEO 封面：视频帖优先自定义封面，图片帖用主图；无可用封面时为 None。"""
        if self.is_video:
            return self.cover if self.cover.name else None
        return self.image if self.image.name else None


class GalleryComment(models.Model):
    """乡愁跟帖：核验身份后的会员留言，仅文字 + 表情，发布后直接展示，无需审核。"""

    photo = models.ForeignKey(
        SceneryPhoto, verbose_name="所属主帖",
        related_name="comments", on_delete=models.CASCADE,
    )
    member_no = models.CharField("会员编号", max_length=32, db_index=True)
    name = models.CharField("姓名", max_length=20)
    body = models.CharField("留言", max_length=200, help_text="仅文字与表情，最多 200 字")
    is_removed = models.BooleanField(
        "已隐藏", default=False,
        help_text="管理员标记后前台不再展示，记录保留便于核查",
    )
    created_at = models.DateTimeField("发布时间", auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["created_at", "id"]
        verbose_name = "乡愁跟帖"
        verbose_name_plural = "乡愁跟帖"
        indexes = [
            models.Index(fields=["photo", "created_at"], name="gallery_comment_photo_idx"),
        ]

    def __str__(self):
        return f"{self.name} · {self.body[:20]}"

    def save(self, *args, **kwargs):
        self.member_no = (self.member_no or "").strip().lower()
        self.name = (self.name or "").strip()
        self.body = (self.body or "").strip()
        super().save(*args, **kwargs)

    @property
    def body_short(self):
        return self.body if len(self.body) <= 30 else f"{self.body[:30]}…"

    @property
    def photo_title(self):
        return self.photo.title or f"乡愁照片 {self.photo.pk}"


class GalleryPostLike(models.Model):
    """主帖点赞：一个会员编号对同一主帖仅一条记录，可再次点击取消。"""

    photo = models.ForeignKey(
        SceneryPhoto, verbose_name="所属主帖",
        related_name="likes", on_delete=models.CASCADE,
    )
    member_no = models.CharField("会员编号", max_length=32, db_index=True)
    created_at = models.DateTimeField("点赞时间", auto_now_add=True)

    class Meta:
        ordering = ["-id"]
        verbose_name = "主帖点赞"
        verbose_name_plural = "主帖点赞"
        constraints = [
            models.UniqueConstraint(
                fields=["photo", "member_no"], name="gallery_post_like_uniq",
            ),
        ]

    def __str__(self):
        return f"{self.member_no} · 主帖 {self.photo_id}"

    def save(self, *args, **kwargs):
        self.member_no = (self.member_no or "").strip().lower()
        super().save(*args, **kwargs)


class GalleryCommentLike(models.Model):
    """跟帖点赞：一个会员编号对同一条评论仅一条记录，可再次点击取消。"""

    comment = models.ForeignKey(
        GalleryComment, verbose_name="所属跟帖",
        related_name="likes", on_delete=models.CASCADE,
    )
    member_no = models.CharField("会员编号", max_length=32, db_index=True)
    created_at = models.DateTimeField("点赞时间", auto_now_add=True)

    class Meta:
        ordering = ["-id"]
        verbose_name = "跟帖点赞"
        verbose_name_plural = "跟帖点赞"
        constraints = [
            models.UniqueConstraint(
                fields=["comment", "member_no"], name="gallery_comment_like_uniq",
            ),
        ]

    def __str__(self):
        return f"{self.member_no} · 跟帖 {self.comment_id}"

    def save(self, *args, **kwargs):
        self.member_no = (self.member_no or "").strip().lower()
        super().save(*args, **kwargs)


# ===================== 万能墙（会员发帖交流） =====================


class WallPost(models.Model):
    """万能墙主帖：实名认证会员发布的交流帖，先发后审，后台可隐藏/置顶/加精。"""

    SECTION_FIND = "find-folks"
    SECTION_STUDY = "study"
    SECTION_INTERN = "intern"
    SECTION_LIFE = "life"
    SECTION_BUBBLE = "bubble"
    SECTION_EVENT = "event"

    SECTION_CHOICES = [
        (SECTION_FIND, "生活分享"),
        (SECTION_STUDY, "学业与成长"),
        (SECTION_INTERN, "实习与内推"),
        (SECTION_LIFE, "生活互助"),
        (SECTION_BUBBLE, "树洞与情感"),
        (SECTION_EVENT, "活动召集"),
    ]
    SECTION_MAP = dict(SECTION_CHOICES)

    title = models.CharField("标题", max_length=80, blank=True, default="")
    section = models.CharField(
        "分区", max_length=16, choices=SECTION_CHOICES,
        default=SECTION_BUBBLE, db_index=True,
    )
    body = models.TextField(
        "正文", blank=True, default="",
        help_text="支持换行分段；仅文字与表情，不支持 HTML 标签",
    )
    image = models.ImageField(
        "图片", upload_to="wall/post/", blank=True, default="",
        validators=[validate_image_size],
        help_text="选填，与视频二选一；建议长边 1600px、2MB 以内",
    )
    video = models.FileField(
        "视频", upload_to="wall/video/", blank=True, default="",
        validators=[validate_video],
        help_text="选填，与图片二选一；仅 mp4/mov、20MB 以内、15 秒以内",
    )
    cover = models.ImageField(
        "封面图（视频帖选填）", upload_to="wall/post/", blank=True, default="",
        validators=[validate_image_size],
        help_text="视频帖列表卡片用封面；不传则显示默认视频占位图",
    )
    # 作者快照：发帖时从会员台账拷贝，避免后续台账变更影响历史帖
    member_no = models.CharField("会员编号", max_length=32, db_index=True)
    name = models.CharField("姓名", max_length=20)
    school = models.CharField("学校", max_length=100, blank=True, default="")
    major_grade = models.CharField("专业年级", max_length=100, blank=True, default="")
    town = models.CharField("镇街", max_length=30, blank=True, default="")
    gender = models.CharField("性别", max_length=10, blank=True, default="")
    is_hidden = models.BooleanField("已隐藏", default=False, help_text="后台下架后前台不再展示，记录保留")
    is_pinned = models.BooleanField("置顶", default=False)
    is_featured = models.BooleanField("精华", default=False)
    view_count = models.PositiveIntegerField("浏览量", default=0)
    created_at = models.DateTimeField("发布时间", auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField("更新时间", auto_now=True)

    class Meta:
        ordering = ["-is_pinned", "-created_at"]
        verbose_name = "墙帖"
        verbose_name_plural = "墙帖"
        indexes = [
            models.Index(
                fields=["is_hidden", "section", "-created_at"],
                name="wall_post_sec_idx",
            ),
        ]

    def __str__(self):
        return self.display_title

    def get_absolute_url(self):
        return reverse("gallery:wall_detail", args=[self.pk])

    @property
    def display_title(self):
        """标题留空时，依次用正文首行、默认文案兜底，避免列表/详情出现空白标题。"""
        title = (self.title or "").strip()
        if title:
            return title
        body = (self.body or "").strip()
        if body:
            first_line = body.splitlines()[0].strip()
            if first_line:
                return first_line[:20] + ("…" if len(first_line) > 20 else "")
        return "交流帖"

    @property
    def section_label(self):
        return self.SECTION_MAP.get(self.section, self.section)

    @property
    def major_only(self):
        """从「专业 学历年级」自由文本中剥离学历年级段，仅保留专业名称。"""
        raw = (self.major_grade or "").strip()
        if not raw:
            return ""
        match = _GRADE_START_RE.search(raw)
        if match:
            raw = raw[:match.start()].strip()
        return raw

    @property
    def major_grade_display(self):
        """去掉学历前缀（本科/专科/…），保留「专业 年级」，如 智能科学与技术 2024级；占位词视为留空。"""
        raw = (self.major_grade or "").strip()
        if not raw:
            return ""
        cleaned = _GRADE_START_RE.sub(" ", raw)
        cleaned = re.sub(r"\s+", " ", cleaned).strip()
        if cleaned.lower() in _BLANK_PLACEHOLDERS:
            return ""
        return cleaned

    @property
    def gender_display(self):
        return _GENDER_DISPLAY.get((self.gender or "").strip(), "")

    @property
    def is_video(self):
        return bool(self.video.name)

    @property
    def cover_image(self):
        if self.is_video:
            return self.cover if self.cover.name else None
        return self.image if self.image.name else None

    @property
    def like_count(self):
        return self.likes.count()

    @property
    def comment_count(self):
        return self.comments.filter(is_removed=False).count()

    def clean(self):
        """图片与视频二选一，不能同时上传。"""
        if self.image.name and self.video.name:
            raise ValidationError("图片与视频只能选一种，请勿同时上传。")

    def save(self, *args, **kwargs):
        self.member_no = (self.member_no or "").strip().lower()
        self.name = (self.name or "").strip()
        self.title = (self.title or "").strip()
        self.body = (self.body or "").strip()
        super().save(*args, **kwargs)


class WallComment(models.Model):
    """墙帖跟帖：实名认证会员留言，仅文字 + 表情。"""

    post = models.ForeignKey(
        WallPost, verbose_name="所属主帖",
        related_name="comments", on_delete=models.CASCADE,
    )
    member_no = models.CharField("会员编号", max_length=32, db_index=True)
    name = models.CharField("姓名", max_length=20)
    body = models.CharField("留言", max_length=200, help_text="仅文字与表情，最多 200 字")
    parent = models.ForeignKey(
        "self", verbose_name="回复的跟帖", null=True, blank=True,
        on_delete=models.SET_NULL, related_name="replies",
    )
    reply_no = models.CharField("被回复者编号快照", max_length=32, blank=True, default="")
    is_removed = models.BooleanField("已隐藏", default=False)
    created_at = models.DateTimeField("发布时间", auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["created_at", "id"]
        verbose_name = "墙帖跟帖"
        verbose_name_plural = "墙帖跟帖"
        indexes = [
            models.Index(fields=["post", "created_at"], name="wall_comment_post_idx"),
        ]

    @property
    def is_reply(self):
        return self.parent_id is not None

    @property
    def reply_display(self):
        """被回复者会员编号：父评论仍在取其编号，否则回退到发布时快照。"""
        if self.parent_id:
            try:
                return self.parent.member_no
            except WallComment.DoesNotExist:
                pass
        return self.reply_no

    def __str__(self):
        return f"{self.name} · {self.body[:20]}"

    def save(self, *args, **kwargs):
        self.member_no = (self.member_no or "").strip().lower()
        self.name = (self.name or "").strip()
        self.body = (self.body or "").strip()
        super().save(*args, **kwargs)


class WallPostLike(models.Model):
    """主帖点赞：一个会员编号对同一主帖仅一条记录，可再次点击取消。"""

    post = models.ForeignKey(
        WallPost, verbose_name="所属主帖",
        related_name="likes", on_delete=models.CASCADE,
    )
    member_no = models.CharField("会员编号", max_length=32, db_index=True)
    created_at = models.DateTimeField("点赞时间", auto_now_add=True)

    class Meta:
        ordering = ["-id"]
        verbose_name = "墙帖点赞"
        verbose_name_plural = "墙帖点赞"
        constraints = [
            models.UniqueConstraint(
                fields=["post", "member_no"], name="wall_post_like_uniq",
            ),
        ]

    def __str__(self):
        return f"{self.member_no} · 墙帖 {self.post_id}"

    def save(self, *args, **kwargs):
        self.member_no = (self.member_no or "").strip().lower()
        super().save(*args, **kwargs)


class WallCommentLike(models.Model):
    """跟帖点赞：一个会员编号对同一条评论仅一条记录，可再次点击取消。"""

    comment = models.ForeignKey(
        WallComment, verbose_name="所属跟帖",
        related_name="likes", on_delete=models.CASCADE,
    )
    member_no = models.CharField("会员编号", max_length=32, db_index=True)
    created_at = models.DateTimeField("点赞时间", auto_now_add=True)

    class Meta:
        ordering = ["-id"]
        verbose_name = "墙帖跟帖点赞"
        verbose_name_plural = "墙帖跟帖点赞"
        constraints = [
            models.UniqueConstraint(
                fields=["comment", "member_no"], name="wall_comment_like_uniq",
            ),
        ]

    def __str__(self):
        return f"{self.member_no} · 跟帖 {self.comment_id}"

    def save(self, *args, **kwargs):
        self.member_no = (self.member_no or "").strip().lower()
        super().save(*args, **kwargs)

