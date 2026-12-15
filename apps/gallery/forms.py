import re

from django import forms
from django.core import signing
from django.utils import timezone

from apps.member.models import MemberRegistration

from csaw_web.validators import validate_image_size, validate_video
from .models import GalleryComment, WallComment, WallPost

TS_SALT = "csaw.gallery.comment.ts"
VERIFY_TS_SALT = "csaw.gallery.verify.ts"
MIN_FILL_SECONDS = 2

# ---- 防频繁灌水（简单级别） ----
GAP_SECONDS = 30          # 同一会员对同一主帖两次留言的最小间隔
MAX_PER_PHOTO = 10        # 同一会员对同一主帖最多留言条数
DUPLICATE_WINDOW = 60     # 该时间窗内相同正文不允许重复提交

# 正文不允许出现 HTML 标签尖括号（防注入），其余中文、数字、标点与 emoji 均允许
TAG_RE = re.compile(r"[<>]")


class _TimestampForm(forms.Form):
    """带蜜罐字段与填写时间戳的基础表单，用于拦截机器快速提交。"""

    website = forms.CharField(
        required=False, widget=forms.TextInput(attrs={
            "class": "hp-field", "tabindex": "-1",
            "autocomplete": "off", "aria-hidden": "true",
        }), label="",
    )
    ts = forms.CharField(required=False, widget=forms.HiddenInput)

    ts_salt = TS_SALT

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not self.is_bound:
            self.fields["ts"].initial = signing.dumps(
                timezone.now().timestamp(), salt=self.ts_salt,
            )

    @property
    def is_spam(self):
        return bool((self.data.get("website") or "").strip())

    def clean_ts(self):
        raw_ts = (self.cleaned_data.get("ts") or "").strip()
        if raw_ts:
            try:
                stamp = float(signing.loads(raw_ts, salt=self.ts_salt, max_age=7200))
            except (signing.BadSignature, signing.SignatureExpired, ValueError):
                self.add_error(None, "页面已过期，请刷新后重新填写")
            else:
                if timezone.now().timestamp() - stamp < MIN_FILL_SECONDS:
                    self.add_error(None, "提交太快了，请确认内容后重新提交")
        return raw_ts


class VerifyForm(_TimestampForm):
    """身份核验：凭真实姓名 + 会员编号与会员台账匹配，通过后状态写入会话。"""

    ts_salt = VERIFY_TS_SALT

    name = forms.CharField(
        label="真实姓名", max_length=20,
        widget=forms.TextInput(attrs={"placeholder": "请输入与会员台账一致的真实姓名", "autocomplete": "name"}),
    )
    member_no = forms.CharField(
        label="会员编号", max_length=32,
        widget=forms.TextInput(attrs={"placeholder": "如 wdl11111", "autocomplete": "off", "inputmode": "text"}),
    )

    def clean(self):
        cleaned = super().clean()
        member_no = (cleaned.get("member_no") or "").strip().lower()
        name = (cleaned.get("name") or "").strip()
        cleaned["member_no"] = member_no
        cleaned["name"] = name

        if not member_no or not name:
            return cleaned

        member = MemberRegistration.objects.filter(member_no__iexact=member_no).first()
        if member is None or member.name != name:
            raise forms.ValidationError("姓名与会员编号不匹配，请核对信息后重试")
        if member.status != "active":
            raise forms.ValidationError("该会员当前会籍状态不可留言，请联系组织负责人")
        return cleaned


class CommentForm(_TimestampForm):
    """跟帖表单：仅文字 + 表情，不提供图片/动图上传。"""

    body = forms.CharField(
        label="留言", max_length=200,
        widget=forms.Textarea(attrs={
            "rows": "3", "maxlength": "200",
        }),
    )

    def __init__(self, photo, member, *args, **kwargs):
        self.photo = photo
        self.member = member  # {"member_no": ..., "name": ...}
        super().__init__(*args, **kwargs)
        self.fields["body"].widget.attrs["placeholder"] = photo.comment_hint("placeholder")

    def clean_body(self):
        body = (self.cleaned_data.get("body") or "").strip()
        if not body:
            raise forms.ValidationError("留言内容不能为空")
        if TAG_RE.search(body):
            raise forms.ValidationError("留言不支持 HTML 标签，请只使用文字与表情")
        return body

    def clean(self):
        cleaned = super().clean()
        body = (cleaned.get("body") or "").strip()
        if not body or self.errors:
            return cleaned

        member_no = self.member["member_no"]
        qs = GalleryComment.objects.filter(
            photo=self.photo, member_no=member_no, is_removed=False,
        )

        latest = qs.order_by("-created_at", "-id").first()
        if latest is not None:
            elapsed = (timezone.now() - latest.created_at).total_seconds()
            if elapsed < GAP_SECONDS:
                raise forms.ValidationError(
                    f"留言间隔需满 {GAP_SECONDS} 秒，请稍后再试"
                )

        if qs.count() >= MAX_PER_PHOTO:
            raise forms.ValidationError("你在本帖下的留言已达上限，请联系管理员")

        recent = qs.filter(
            body=body,
            created_at__gte=timezone.now() - timezone.timedelta(seconds=DUPLICATE_WINDOW),
        ).exists()
        if recent:
            raise forms.ValidationError("内容与刚刚的留言重复，请勿重复提交")

        return cleaned

    def save(self):
        comment = GalleryComment(
            photo=self.photo,
            member_no=self.member["member_no"],
            name=self.member["name"],
            body=self.cleaned_data["body"],
        )
        comment.save()
        return comment


# ===================== 万能墙表单 =====================

WALL_POST_TS_SALT = "csaw.wall.post.ts"
WALL_COMMENT_TS_SALT = "csaw.wall.comment.ts"
WALL_TITLE_MAX = 20
WALL_BODY_MAX = 1000


class WallPostForm(_TimestampForm):
    """墙帖发布：实名认证会员填写标题、分区、正文，可选一张图或一段视频。"""

    ts_salt = WALL_POST_TS_SALT

    title = forms.CharField(
        label="标题", max_length=WALL_TITLE_MAX, required=False,
        widget=forms.TextInput(attrs={"placeholder": "一句话说清你想发的内容",
                                      "maxlength": WALL_TITLE_MAX}),
    )
    section = forms.ChoiceField(
        label="分区", choices=WallPost.SECTION_CHOICES, widget=forms.Select,
    )
    body = forms.CharField(
        label="正文", max_length=WALL_BODY_MAX, required=False,
        widget=forms.Textarea(attrs={"rows": "5", "maxlength": WALL_BODY_MAX,
                                    "placeholder": "支持换行分段，仅文字与表情"}),
    )
    image = forms.ImageField(
        label="配图", required=False, validators=[validate_image_size],
        widget=forms.FileInput(attrs={"accept": ".jpg,.jpeg,.png"}),
    )
    video = forms.FileField(
        label="视频", required=False, validators=[validate_video],
        widget=forms.FileInput(attrs={"accept": ".mp4,.mov"}),
    )
    cover = forms.ImageField(
        label="视频封面", required=False, validators=[validate_image_size],
        widget=forms.FileInput(attrs={"accept": ".jpg,.jpeg,.png"}),
    )

    def __init__(self, member, *args, **kwargs):
        self.member = member  # {"member_no","name","school","major_grade","town"}
        super().__init__(*args, **kwargs)

    def clean_title(self):
        return (self.cleaned_data.get("title") or "").strip()

    def clean_body(self):
        body = (self.cleaned_data.get("body") or "").strip()
        if body and TAG_RE.search(body):
            raise forms.ValidationError("正文不支持 HTML 标签，请只使用文字与表情")
        return body

    def clean(self):
        cleaned = super().clean()
        if self.errors:
            return cleaned
        title = (cleaned.get("title") or "").strip()
        body = (cleaned.get("body") or "").strip()
        if not title and not body:
            self.add_error(None, "标题和正文至少填写一项")
        if cleaned.get("image") and cleaned.get("video"):
            self.add_error("video", "图片与视频只能选一种，请勿同时上传")
        return cleaned

    def save(self):
        d = self.cleaned_data
        m = self.member
        post = WallPost(
            title=d["title"],
            section=d["section"],
            body=d["body"],
            member_no=m["member_no"],
            name=m["name"],
            school=m.get("school", ""),
            major_grade=m.get("major_grade", ""),
            town=m.get("town", ""),
            gender=m.get("gender", ""),
        )
        if d.get("image"):
            post.image = d["image"]
        if d.get("video"):
            post.video = d["video"]
            if d.get("cover"):
                post.cover = d["cover"]
        post.save()
        return post


class WallCommentForm(_TimestampForm):
    """墙帖跟帖：仅文字 + 表情，最多 200 字。"""

    ts_salt = WALL_COMMENT_TS_SALT

    body = forms.CharField(
        label="留言", max_length=200,
        widget=forms.Textarea(attrs={"rows": "3", "maxlength": "200"}),
    )

    def __init__(self, post, member, *args, **kwargs):
        self.post = post
        self.member = member
        super().__init__(*args, **kwargs)
        self._reply_parent = None
        self._reply_target = None

    def clean_body(self):
        body = (self.cleaned_data.get("body") or "").strip()
        if not body:
            raise forms.ValidationError("留言内容不能为空")
        if TAG_RE.search(body):
            raise forms.ValidationError("留言不支持 HTML 标签，请只使用文字与表情")
        return body

    def clean(self):
        cleaned = super().clean()
        if self.errors:
            return cleaned
        target_id = (self.data.get("reply_to") or "").strip()
        if target_id:
            target = WallComment.objects.filter(
                pk=target_id, post=self.post, is_removed=False,
            ).first()
            if target is None:
                self.add_error(None, "回复的留言不存在或已被删除")
                return cleaned
            # 层级固定两层：回复一条回复时，仍归到其所属顶层评论之下
            self._reply_parent = target.parent or target
            self._reply_target = target
        return cleaned

    def save(self):
        comment = WallComment(
            post=self.post,
            member_no=self.member["member_no"],
            name=self.member["name"],
            body=self.cleaned_data["body"],
            parent=self._reply_parent,
            reply_no=self._reply_target.member_no if self._reply_target else "",
        )
        comment.save()
        return comment
