import re

from django import forms
from django.core import signing
from django.utils import timezone

from apps.member.models import MemberRegistration

from .models import Enrollment, Event

PHONE_RE = re.compile(r"^1[3-9]\d{9}$")

TS_SALT = "csaw.events.signup.ts"
MIN_FILL_SECONDS = 2


class SignupForm(forms.Form):
    """活动报名表单：免登录，凭真实姓名 + 会员编号与会员台账核验。"""

    name = forms.CharField(
        label="真实姓名", max_length=20,
        widget=forms.TextInput(attrs={"placeholder": "请输入与会员台账一致的真实姓名", "autocomplete": "name"}),
    )
    member_no = forms.CharField(
        label="会员编号", max_length=32,
        widget=forms.TextInput(attrs={"placeholder": "如 wdl11111", "autocomplete": "off", "inputmode": "text"}),
    )
    phone = forms.CharField(
        label="手机号", max_length=11,
        widget=forms.TextInput(attrs={"placeholder": "用于报名通知与签到核对", "autocomplete": "tel", "inputmode": "numeric", "maxlength": "11"}),
    )
    note = forms.CharField(
        label="备注", max_length=200, required=False,
        widget=forms.Textarea(attrs={"placeholder": "选填，特殊情况或需求说明", "rows": "2"}),
    )

    # 蜜罐字段：正常用户看不到、不会填；被填写即视为机器提交
    website = forms.CharField(
        required=False, widget=forms.TextInput(attrs={
            "class": "hp-field", "tabindex": "-1",
            "autocomplete": "off", "aria-hidden": "true",
        }), label="",
    )
    ts = forms.CharField(required=False, widget=forms.HiddenInput)

    def __init__(self, event: Event, *args, **kwargs):
        self.event = event
        super().__init__(*args, **kwargs)
        if not self.is_bound:
            self.fields["ts"].initial = signing.dumps(
                timezone.now().timestamp(), salt=TS_SALT,
            )

    @property
    def is_spam(self):
        return bool((self.data.get("website") or "").strip())

    def clean_ts(self):
        return (self.cleaned_data.get("ts") or "").strip()

    def clean_phone(self):
        phone = (self.cleaned_data.get("phone") or "").strip()
        if phone and not PHONE_RE.match(phone):
            raise forms.ValidationError("请输入正确的 11 位手机号")
        return phone

    def clean(self):
        cleaned = super().clean()

        raw_ts = (cleaned.get("ts") or "").strip()
        if raw_ts:
            try:
                stamp = float(signing.loads(raw_ts, salt=TS_SALT, max_age=7200))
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

        # 与会员台账核验：编号 + 姓名匹配，且会籍为在籍
        member = MemberRegistration.objects.filter(member_no__iexact=member_no).first()
        if member is None or member.name != name:
            raise forms.ValidationError("姓名与会员编号不匹配，请核对信息后重试")
        if member.status != "active":
            raise forms.ValidationError("该会员当前会籍状态不可报名，请联系组织负责人")

        # 防同一会员重复报名同一活动
        if Enrollment.objects.filter(event=self.event, member_no=member_no).exists():
            raise forms.ValidationError("你已报名该活动，请勿重复提交")

        return cleaned

    def save(self):
        enrollment = Enrollment(
            event=self.event,
            member_no=self.cleaned_data["member_no"],
            name=self.cleaned_data["name"],
            phone=self.cleaned_data.get("phone", ""),
            note=self.cleaned_data.get("note", ""),
        )
        enrollment.save()
        return enrollment
