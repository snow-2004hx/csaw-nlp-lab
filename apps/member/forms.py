import os
import re

from django import forms
from django.core import signing
from django.utils import timezone

from .models import (
    CLAIM_FILE_EXT,
    CLAIM_FILE_MAX_COUNT,
    CLAIM_FILE_MAX_MB,
    CLAIM_TYPE_CHOICES,
    MemberRegistration,
    MemberVerification,
    PointsClaim,
    PointsClaimAttachment,
    VERIFY_STATUS_PENDING,
)

PHONE_RE = re.compile(r"^1[3-9]\d{9}$")

# 表单时间戳签名盐值：用于识别「秒填」脚本提交
TS_SALT = "csaw.member.register.ts"
MIN_FILL_SECONDS = 2


class MemberRegistrationForm(forms.ModelForm):
    # 蜜罐字段：正常用户看不到、不会填；被填写即视为机器提交
    website = forms.CharField(
        required=False,
        widget=forms.TextInput(attrs={
            "class": "hp-field", "tabindex": "-1",
            "autocomplete": "off", "aria-hidden": "true",
        }),
        label="",
    )
    # 页面渲染时间签名，用于判断填写耗时是否合理
    ts = forms.CharField(required=False, widget=forms.HiddenInput)

    class Meta:
        model = MemberRegistration
        fields = [
            "name", "gender", "town", "phone", "school", "major_grade",
            "graduation_year", "political", "specialty", "join_return",
        ]
        widgets = {
            "name": forms.TextInput(attrs={
                "placeholder": "请输入真实姓名", "autocomplete": "name",
            }),
            "town": forms.TextInput(attrs={
                "placeholder": "如：仙女山街道 / 白马镇", "autocomplete": "address-level2",
            }),
            "phone": forms.TextInput(attrs={
                "placeholder": "用于联络登记，11 位手机号",
                "autocomplete": "tel", "inputmode": "numeric", "maxlength": "11",
            }),
            "school": forms.TextInput(attrs={
                "placeholder": "如：重庆科技大学", "autocomplete": "organization",
            }),
            "major_grade": forms.TextInput(attrs={
                "placeholder": "如：计算机科学与技术 本科2025级", "autocomplete": "off",
            }),
            "graduation_year": forms.NumberInput(attrs={
                "placeholder": "如：2028", "inputmode": "numeric",
                "min": "2020", "max": "2035",
            }),
            "specialty": forms.Textarea(
                attrs={"placeholder": "选填，如：写作、摄影、乐器、体育等", "rows": "2"}
            ),
            "gender": forms.RadioSelect,
            "political": forms.RadioSelect,
            "join_return": forms.RadioSelect,
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # 去掉单选组里默认插入的空选项（如 "- Select an option -"）
        for name in ("gender", "political", "join_return"):
            self.fields[name].choices = [
                choice for choice in self.fields[name].choices if choice[0]
            ]
        # GET 渲染时写入签名时间戳；POST 时由隐藏域带回
        if not self.is_bound:
            self.fields["ts"].initial = signing.dumps(
                timezone.now().timestamp(), salt=TS_SALT
            )

    @property
    def is_spam(self):
        """蜜罐命中：静默丢弃，前台照常显示成功，不给机器反馈。"""
        return bool((self.data.get("website") or "").strip())

    def clean_ts(self):
        """仅做格式清洗，校验逻辑放在 clean() 里，便于统一显示在表单顶部。"""
        return (self.cleaned_data.get("ts") or "").strip()

    def clean(self):
        """统一去空格，并校验页面时间戳（防机器秒填）。"""
        cleaned_data = super().clean()

        raw = (cleaned_data.get("ts") or "").strip()
        if raw:
            try:
                stamp = float(signing.loads(raw, salt=TS_SALT, max_age=7200))
            except (signing.BadSignature, signing.SignatureExpired, ValueError):
                self.add_error(None, "页面已过期，请刷新后重新填写")
            else:
                if timezone.now().timestamp() - stamp < MIN_FILL_SECONDS:
                    self.add_error(None, "提交太快了，请确认信息后重新提交")

        for field in ("name", "town", "school", "major_grade", "specialty"):
            value = cleaned_data.get(field)
            if isinstance(value, str):
                cleaned_data[field] = value.strip()

        # 查重：姓名、镇街、学校、专业年级四项完全一致，视为重复登记
        if all(cleaned_data.get(k) for k in ("name", "town", "school", "major_grade")):
            duplicate = MemberRegistration.objects.filter(
                name=cleaned_data["name"],
                town=cleaned_data["town"],
                school=cleaned_data["school"],
                major_grade=cleaned_data["major_grade"],
            ).exists()
            if duplicate:
                self.add_error(None, "该姓名、镇街、学校与专业年级已登记过，请勿重复提交")
        return cleaned_data

    def clean_phone(self):
        phone = self.cleaned_data.get("phone", "").strip()
        if not PHONE_RE.match(phone):
            raise forms.ValidationError("请输入正确的 11 位手机号")
        if MemberRegistration.objects.filter(phone=phone).exists():
            raise forms.ValidationError("该手机号已提交过登记信息，请勿重复提交")
        return phone

    def clean_graduation_year(self):
        year = self.cleaned_data.get("graduation_year")
        if year is None:
            return year
        if not (2020 <= year <= 2035):
            raise forms.ValidationError("请填写合理的毕业年份")
        return year


# ---- 积分申报 ----

CLAIM_TS_SALT = "csaw.member.claim.ts"


class MultipleFileInput(forms.FileInput):
    """支持多选的文件输入：绕过内置单文件控件对 multiple 的限制。"""

    def __init__(self, attrs=None):
        base_attrs = dict(attrs or {})
        base_attrs.pop("multiple", None)
        super().__init__(base_attrs)
        self.attrs["multiple"] = "multiple"

    def value_from_datadict(self, data, files, name):
        return files.getlist(name)


class ClaimForm(forms.Form):
    """加分申报表单：免登录，凭真实姓名 + 会员编号与台账核验，材料必填。"""

    name = forms.CharField(
        label="真实姓名", max_length=20,
        widget=forms.TextInput(attrs={"placeholder": "请输入与会员台账一致的真实姓名", "autocomplete": "name"}),
    )
    member_no = forms.CharField(
        label="会员编号", max_length=32,
        widget=forms.TextInput(attrs={"placeholder": "如 wdl11111", "autocomplete": "off", "inputmode": "text"}),
    )
    claim_type = forms.ChoiceField(
        label="加分类型", choices=CLAIM_TYPE_CHOICES,
        widget=forms.Select,
    )
    item = forms.CharField(
        label="活动/事项名称", max_length=120,
        widget=forms.TextInput(attrs={"placeholder": "具体活动名、赛事名或任职岗位", "autocomplete": "off"}),
    )
    happened_on = forms.DateField(
        label="发生日期",
        widget=forms.DateInput(attrs={"type": "date"}),
    )
    note = forms.CharField(
        label="补充说明", required=False, max_length=200,
        widget=forms.Textarea(attrs={"placeholder": "选填，补充情况或需求说明", "rows": "2"}),
    )
    attachments = forms.Field(
        label="证明材料", required=False,
        widget=MultipleFileInput(attrs={"accept": ".jpg,.jpeg,.png,.pdf"}),
    )

    website = forms.CharField(
        required=False, widget=forms.TextInput(attrs={
            "class": "hp-field", "tabindex": "-1",
            "autocomplete": "off", "aria-hidden": "true",
        }), label="",
    )
    ts = forms.CharField(required=False, widget=forms.HiddenInput)

    def __init__(self, *args, instance=None, **kwargs):
        self.instance = instance
        super().__init__(*args, **kwargs)
        if not self.is_bound:
            self.fields["ts"].initial = signing.dumps(
                timezone.now().timestamp(), salt=CLAIM_TS_SALT,
            )
            if instance is not None:
                self.initial.update({
                    "name": instance.name,
                    "member_no": instance.member_no,
                    "claim_type": instance.claim_type,
                    "item": instance.item,
                    "happened_on": instance.happened_on,
                    "note": instance.note,
                })

    @property
    def is_spam(self):
        return bool((self.data.get("website") or "").strip())

    def clean_ts(self):
        return (self.cleaned_data.get("ts") or "").strip()

    def clean(self):
        cleaned = super().clean()

        raw_ts = (cleaned.get("ts") or "").strip()
        if raw_ts:
            try:
                stamp = float(signing.loads(raw_ts, salt=CLAIM_TS_SALT, max_age=7200))
            except (signing.BadSignature, signing.SignatureExpired, ValueError):
                self.add_error(None, "页面已过期，请刷新后重新填写")
            else:
                if timezone.now().timestamp() - stamp < MIN_FILL_SECONDS:
                    self.add_error(None, "提交太快了，请确认信息后重新提交")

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
            raise forms.ValidationError("该会员当前会籍状态不可申报，请联系组织负责人")
        return cleaned

    def clean_happened_on(self):
        day = self.cleaned_data.get("happened_on")
        if day and day > timezone.localdate():
            raise forms.ValidationError("发生日期不能晚于今天")
        return day

    def clean_attachments(self):
        files = self.files.getlist("attachments")
        # 编辑时已有旧材料，本次可不补传；新建时至少一份
        existing = self.instance.attachments.count() if self.instance else 0
        if not files and existing == 0:
            raise forms.ValidationError("请上传至少一份证明材料（证书、聘书、实践证明等）")
        if len(files) + existing > CLAIM_FILE_MAX_COUNT:
            raise forms.ValidationError(f"最多上传 {CLAIM_FILE_MAX_COUNT} 份证明材料")
        for f in files:
            ext = os.path.splitext(f.name)[1].lower()
            if ext not in CLAIM_FILE_EXT:
                raise forms.ValidationError("材料仅支持 jpg、png、pdf 格式")
            if f.size > CLAIM_FILE_MAX_MB * 1024 * 1024:
                raise forms.ValidationError(f"单份材料请控制在 {CLAIM_FILE_MAX_MB}MB 以内")
        return files

    def save(self):
        data = self.cleaned_data
        if self.instance is not None:
            claim = self.instance
            claim.name = data["name"]
            claim.member_no = data["member_no"]
            claim.claim_type = data["claim_type"]
            claim.item = data["item"]
            claim.happened_on = data["happened_on"]
            claim.note = data.get("note", "")
            # 驳回后重新提交：回到待审核，清空上次审核结论
            claim.status = "pending"
            claim.review_note = ""
            claim.reviewed_by = None
            claim.reviewed_at = None
            claim.linked_record = None
        else:
            claim = PointsClaim(
                name=data["name"],
                member_no=data["member_no"],
                claim_type=data["claim_type"],
                item=data["item"],
                happened_on=data["happened_on"],
                note=data.get("note", ""),
            )
        claim.save()

        for f in data.get("attachments", []):
            PointsClaimAttachment.objects.create(
                claim=claim, file=f, original_name=f.name,
            )
        return claim


# ---- 万能墙实名认证 ----

VERIFY_TS_SALT = "csaw.member.verify.ts"
VERIFY_IMG_EXT = {".jpg", ".jpeg", ".png"}
VERIFY_IMG_MAX_MB = 2


class VerifyUploadForm(forms.Form):
    """墙友认证：凭姓名 + 会员编号核对在籍台账，上传学信网截图，提交后进入后台审核。"""

    name = forms.CharField(
        label="真实姓名", max_length=20,
        widget=forms.TextInput(attrs={"placeholder": "请输入与会员台账一致的真实姓名", "autocomplete": "name"}),
    )
    member_no = forms.CharField(
        label="会员编号", max_length=32,
        widget=forms.TextInput(attrs={"placeholder": "如 wdl11111", "autocomplete": "off", "inputmode": "text"}),
    )
    screenshot = forms.ImageField(
        required=False,
        label="学信网截图",
        widget=forms.FileInput(attrs={"accept": ".jpg,.jpeg,.png"}),
        help_text="需能看清姓名、学校、专业与在读状态，2MB 以内",
    )

    website = forms.CharField(
        required=False, widget=forms.TextInput(attrs={
            "class": "hp-field", "tabindex": "-1",
            "autocomplete": "off", "aria-hidden": "true",
        }), label="",
    )
    ts = forms.CharField(required=False, widget=forms.HiddenInput)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not self.is_bound:
            self.fields["ts"].initial = signing.dumps(
                timezone.now().timestamp(), salt=VERIFY_TS_SALT,
            )

    @property
    def is_spam(self):
        return bool((self.data.get("website") or "").strip())

    def clean_ts(self):
        return (self.cleaned_data.get("ts") or "").strip()

    def clean(self):
        cleaned = super().clean()

        raw_ts = (cleaned.get("ts") or "").strip()
        if raw_ts:
            try:
                stamp = float(signing.loads(raw_ts, salt=VERIFY_TS_SALT, max_age=7200))
            except (signing.BadSignature, signing.SignatureExpired, ValueError):
                self.add_error(None, "页面已过期，请刷新后重新填写")
            else:
                if timezone.now().timestamp() - stamp < MIN_FILL_SECONDS:
                    self.add_error(None, "提交太快了，请确认信息后重新提交")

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
            raise forms.ValidationError("该会员当前会籍状态不可认证，请联系组织负责人")

        if MemberVerification.is_approved(member_no):
            raise forms.ValidationError("该会员已通过实名认证，无需重复提交")
        if not cleaned.get("screenshot"):
            self.add_error("screenshot", "请上传学信网截图")
        return cleaned

    def clean_screenshot(self):
        shot = self.cleaned_data.get("screenshot")
        if not shot:
            return shot
        ext = os.path.splitext(shot.name)[1].lower()
        if ext not in VERIFY_IMG_EXT:
            raise forms.ValidationError("学信网截图仅支持 jpg、png 格式")
        if shot.size > VERIFY_IMG_MAX_MB * 1024 * 1024:
            raise forms.ValidationError(f"截图请控制在 {VERIFY_IMG_MAX_MB}MB 以内")
        return shot

    def save(self):
        data = self.cleaned_data
        obj, _ = MemberVerification.objects.get_or_create(
            member_no=data["member_no"],
            defaults={"name": data["name"]},
        )
        obj.name = data["name"]
        obj.screenshot = data["screenshot"]
        obj.status = VERIFY_STATUS_PENDING
        obj.review_note = ""
        obj.reviewed_by = None
        obj.reviewed_at = None
        obj.save()
        return obj
