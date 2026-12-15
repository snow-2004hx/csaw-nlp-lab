import re

from django import forms
from django.core import signing
from django.utils import timezone

from .models import Suggestion

PHONE_RE = re.compile(r"^1[3-9]\d{9}$")

# 与会员登记一致的反垃圾策略：页面时间戳签名 + 蜜罐字段
TS_SALT = "csaw.governance.suggest.ts"
MIN_FILL_SECONDS = 2

CONTENT_MIN = 10
CONTENT_MAX = 800


class SuggestionForm(forms.ModelForm):
    # 蜜罐字段：正常用户看不到，被填写即视为机器提交
    website = forms.CharField(
        required=False,
        widget=forms.TextInput(attrs={
            "class": "hp-field", "tabindex": "-1",
            "autocomplete": "off", "aria-hidden": "true",
        }),
        label="",
    )
    ts = forms.CharField(required=False, widget=forms.HiddenInput)

    class Meta:
        model = Suggestion
        fields = ["category", "content", "contact"]
        widgets = {
            "category": forms.RadioSelect,
            "content": forms.Textarea(attrs={
                "rows": "6",
                "maxlength": str(CONTENT_MAX),
            }),
            "contact": forms.TextInput(attrs={
                "placeholder": "选填，手机号或微信号，方便办理时回访",
                "autocomplete": "off",
                "maxlength": "50",
            }),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["category"].choices = Suggestion.CATEGORY_CHOICES
        self.fields["category"].error_messages["required"] = "请选择一个建议方向"
        self.fields["content"].error_messages["required"] = "请填写建议内容"
        if not self.is_bound:
            self.fields["ts"].initial = signing.dumps(
                timezone.now().timestamp(), salt=TS_SALT
            )

    @property
    def is_spam(self):
        return bool((self.data.get("website") or "").strip())

    def clean_ts(self):
        return (self.cleaned_data.get("ts") or "").strip()

    def clean(self):
        cleaned_data = super().clean()
        raw = (cleaned_data.get("ts") or "").strip()
        if raw:
            try:
                stamp = float(signing.loads(raw, salt=TS_SALT, max_age=7200))
            except (signing.BadSignature, signing.SignatureExpired, ValueError):
                self.add_error(None, "页面已过期，请刷新后重新填写")
            else:
                if timezone.now().timestamp() - stamp < MIN_FILL_SECONDS:
                    self.add_error(None, "提交太快了，请确认内容后重新提交")
        return cleaned_data

    def clean_content(self):
        content = (self.cleaned_data.get("content") or "").strip()
        if len(content) < CONTENT_MIN:
            raise forms.ValidationError(f"请把想法写具体一些（至少 {CONTENT_MIN} 个字）")
        if len(content) > CONTENT_MAX:
            raise forms.ValidationError(f"内容请控制在 {CONTENT_MAX} 字以内")
        return content

    def clean_contact(self):
        contact = (self.cleaned_data.get("contact") or "").strip()
        if contact and contact.isdigit() and not PHONE_RE.match(contact):
            raise forms.ValidationError("手机号格式不正确，或改填微信号")
        return contact