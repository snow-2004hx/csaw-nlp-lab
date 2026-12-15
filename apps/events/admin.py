import csv

from django.contrib import admin
from django.utils import timezone

from .models import Enrollment, Event


@admin.action(description="导出活动清单 CSV（可用 Excel 打开）")
def _export_events_csv(modeladmin, request, queryset):
    """活动清单导出 CSV（可用 Excel 打开）。"""
    stamp = timezone.localdate().strftime("%Y%m%d")
    response = csv_response(f"events_{stamp}.csv")
    writer = csv.writer(response)
    writer.writerow([
        "活动名称", "分类", "主办部门", "地点", "名额", "已报名", "活动积分",
        "报名截止", "活动开始", "活动结束", "状态", "发布时间",
    ])
    for ev in queryset:
        writer.writerow([
            ev.title, ev.category_label, ev.department, ev.location,
            "不限" if ev.quota is None else ev.quota,
            ev.enrolled_count, ev.points,
            timezone.localtime(ev.signup_end).strftime("%Y-%m-%d %H:%M"),
            timezone.localtime(ev.start_at).strftime("%Y-%m-%d %H:%M"),
            timezone.localtime(ev.end_at).strftime("%Y-%m-%d %H:%M"),
            ev.status_label,
            timezone.localtime(ev.created_at).strftime("%Y-%m-%d %H:%M"),
        ])
    return response


@admin.action(description="导出报名名单 CSV（可用 Excel 打开）")
def _export_enrollments_csv(modeladmin, request, queryset):
    """报名名单导出 CSV（可用 Excel 打开）。"""
    stamp = timezone.localdate().strftime("%Y%m%d")
    response = csv_response(f"enrollments_{stamp}.csv")
    writer = csv.writer(response)
    writer.writerow(["姓名", "会员编号", "活动", "手机号", "备注", "签到状态", "报名时间"])
    for row in queryset:
        writer.writerow([
            row.name, row.member_no, row.event.title, row.phone, row.note,
            "已签到" if row.checked_in else "未签到",
            timezone.localtime(row.enrolled_at).strftime("%Y-%m-%d %H:%M"),
        ])
    return response


def csv_response(filename):
    from django.http import HttpResponse
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    response.write("\ufeff")
    return response


@admin.action(description="复制所选活动（生成新副本）")
def duplicate_event(modeladmin, request, queryset):
    for event in queryset:
        event.pk = None
        event.title = f"{event.title}（副本）"
        event.is_cancelled = False
        event.is_published = True
        event.created_by = request.user
        event.save()


@admin.action(description="取消所选活动")
def cancel_event(modeladmin, request, queryset):
    queryset.update(is_cancelled=True)


@admin.action(description="标记为已签到")
def mark_checked_in(modeladmin, request, queryset):
    queryset.update(checked_in=True)


class EnrollmentInline(admin.TabularInline):
    model = Enrollment
    extra = 0
    can_delete = False
    fields = ("name", "member_no", "phone", "checked_in", "enrolled_at")
    readonly_fields = ("name", "member_no", "phone", "enrolled_at")
    verbose_name = "报名记录"
    verbose_name_plural = "报名名单"


@admin.register(Event)
class EventAdmin(admin.ModelAdmin):
    list_display = (
        "title", "category_label", "department", "points", "enrolled_count",
        "status_label", "is_published", "created_at",
    )
    list_filter = ("category", "is_published", "is_cancelled")
    search_fields = ("title", "department", "location", "summary")
    ordering = ("-created_at",)
    list_per_page = 30
    date_hierarchy = "created_at"
    actions = (duplicate_event, cancel_event, _export_events_csv)
    inlines = (EnrollmentInline,)

    fieldsets = (
        ("基本信息", {
            "fields": ("title", "category", "department", "cover", "location", "summary", "content"),
        }),
        ("名额与积分", {
            "fields": ("quota", "points", "checkin_enabled"),
            "description": "活动积分仅记录对应数值，不会自动结算；积分审核与公示由组织部按办法执行。",
        }),
        ("时间安排", {
            "fields": ("signup_start", "signup_end", "start_at", "end_at"),
        }),
        ("发布设置", {
            "fields": ("is_published", "is_cancelled", "created_by"),
        }),
    )
    readonly_fields = ("created_by",)

    def save_model(self, request, obj, form, change):
        if not obj.created_by_id:
            obj.created_by = request.user
        super().save_model(request, obj, form, change)

    @admin.display(description="已报名")
    def enrolled_count(self, obj):
        return obj.enrolled_count

    @admin.display(description="分类")
    def category_label(self, obj):
        return obj.category_label

    @admin.display(description="状态")
    def status_label(self, obj):
        return obj.status_label


@admin.register(Enrollment)
class EnrollmentAdmin(admin.ModelAdmin):
    list_display = ("name", "member_no", "event", "phone", "checked_in", "enrolled_at")
    list_select_related = ("event",)
    list_filter = ("event__category", "checked_in")
    search_fields = ("name", "member_no", "note", "event__title")
    ordering = ("-enrolled_at",)
    list_editable = ("checked_in",)
    list_per_page = 50
    actions = (mark_checked_in, _export_enrollments_csv)
    readonly_fields = ("event", "member_no", "name", "phone", "note", "enrolled_at")

    def has_add_permission(self, request):
        # 报名由前台提交，后台不手工新增
        return False
