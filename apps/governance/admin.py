from django.contrib import admin
from django.utils import timezone
from django.utils.html import format_html

from .models import Suggestion


@admin.action(description="标记为「办理中」")
def mark_processing(modeladmin, request, queryset):
    queryset.update(status="processing")


@admin.action(description="标记为「已办结」")
def mark_closed(modeladmin, request, queryset):
    queryset.update(status="closed")


@admin.register(Suggestion)
class SuggestionAdmin(admin.ModelAdmin):
    list_display = ("number", "category", "status_badge", "content_brief", "submitted_at")
    list_filter = ("status", "category")
    search_fields = ("number", "number_key", "content", "contact")
    ordering = ("-created_at",)
    list_per_page = 30
    date_hierarchy = "created_at"
    actions = (mark_processing, mark_closed)
    readonly_fields = ("number", "number_key", "due_on", "created_at", "replied_at")

    def has_add_permission(self, request):
        # 建议由成员前台提交，后台只做受理与答复，不手工新增
        return False

    fieldsets = (
        ("建议内容", {
            "fields": ("number", "category", "content", "contact", "created_at", "due_on"),
            "description": "编号由系统生成（WDL + 提交日期 + 4 位随机数），"
                           "成员凭编号在「共治建议」页查询进度，请勿修改。",
        }),
        ("办理反馈", {
            "fields": ("status", "reply", "handler", "replied_at"),
            "description": "填写反馈后状态自动转为「已答复」，答复内容会直接展示给提交人；"
                           "承诺 3 个工作日内给出回应，超期请优先处理。",
        }),
    )

    @admin.display(description="办理状态", ordering="status")
    def status_badge(self, obj):
        return format_html(
            '<span class="gov-status gov-status--{}">{}</span>',
            obj.status, obj.get_status_display(),
        )

    @admin.display(description="建议摘要")
    def content_brief(self, obj):
        text = obj.content.replace("\n", " ")
        return text if len(text) <= 60 else f"{text[:60]}…"

    @admin.display(description="提交时间", ordering="created_at")
    def submitted_at(self, obj):
        return timezone.localtime(obj.created_at).strftime("%Y-%m-%d %H:%M")

    def save_model(self, request, obj, form, change):
        if obj.reply and not obj.replied_at:
            obj.replied_at = timezone.now()
            if obj.status in ("pending", "processing"):
                obj.status = "replied"
            obj.handler = obj.handler or request.user
        if obj.reply and not obj.handler_id:
            obj.handler = request.user
        super().save_model(request, obj, form, change)