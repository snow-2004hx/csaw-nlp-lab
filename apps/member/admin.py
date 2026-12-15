import csv

from django import forms
from django.contrib import admin
from django.http import HttpResponse
from django.utils import timezone

from .models import (
    MemberRegistration,
    MemberVerification,
    PointsClaim,
    PointsClaimAttachment,
    PointsRecord,
    VERIFY_STATUS_APPROVED,
    VERIFY_STATUS_REJECTED,
)


class MemberRegistrationAdminForm(forms.ModelForm):
    """后台登记信息表单：去掉单选/下拉字段默认插入的空占位选项。"""

    class Meta:
        model = MemberRegistration
        fields = "__all__"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name in ("gender", "political", "join_return"):
            choices = list(self.fields[name].choices)
            # 保留一个空值占位项（未选择时不默认选中具体选项），
            # 并把默认英文 "- Select an option -" 改为中文「请选择」。
            if choices and choices[0][0] == "":
                choices[0] = ("", "请选择")
            else:
                choices = [("", "请选择")] + choices
            self.fields[name].choices = choices


@admin.action(description="导出为 CSV（可用 Excel 打开）")
def export_csv(modeladmin, request, queryset):
    """把勾选的登记记录导出为 CSV，方便汇总与线下联络。"""
    stamp = timezone.localdate().strftime("%Y%m%d")
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="members_{stamp}.csv"'
    response.write("\ufeff")  # BOM，保证 Excel 打开中文不乱码

    writer = csv.writer(response)
    writer.writerow([
        "姓名", "会员编号", "会籍状态", "性别", "镇街", "手机号", "学校", "专业年级",
        "毕业年份", "政治面貌", "特长", "参加返乡活动", "提交时间",
    ])
    for m in queryset:
        writer.writerow([
            m.name,
            m.member_no or "",
            m.get_status_display(),
            m.get_gender_display(),
            m.town,
            m.phone,
            m.school,
            m.major_grade,
            m.graduation_year,
            m.get_political_display(),
            m.specialty,
            m.get_join_return_display(),
            timezone.localtime(m.created_at).strftime("%Y-%m-%d %H:%M"),
        ])
    return response


@admin.register(MemberRegistration)
class MemberRegistrationAdmin(admin.ModelAdmin):
    form = MemberRegistrationAdminForm
    list_display = ("name", "member_no", "status", "gender", "town", "phone", "school",
                    "major_grade", "graduation_year", "political", "join_return", "created_at")
    list_filter = ("status", "school", "political", "join_return", "gender")
    search_fields = ("name", "member_no", "school", "phone", "town")
    ordering = ("-created_at",)
    readonly_fields = ("created_at",)
    list_per_page = 50
    actions = (export_csv,)
    date_hierarchy = "created_at"

    fieldsets = (
        ("登记信息", {
            "fields": ("name", "gender", "town", "phone", "school", "major_grade",
                       "graduation_year", "political", "specialty", "join_return"),
        }),
        ("会籍管理", {
            "fields": ("member_no", "status"),
            "description": "会员编号由组织部分配；仅「在籍」会员可在线报名活动。",
        }),
    )


@admin.action(description="导出为 CSV（可用 Excel 打开）")
def export_points_csv(modeladmin, request, queryset):
    """导出勾选的积分记录，便于组织部汇总与公示。"""
    stamp = timezone.localdate().strftime("%Y%m%d")
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="points_{stamp}.csv"'
    response.write("\ufeff")

    writer = csv.writer(response)
    writer.writerow(["会员编号", "姓名", "所属版块", "加分/扣分事项", "分值", "发生日期", "积分周期", "备注", "录入人", "录入时间"])
    for r in queryset:
        writer.writerow([
            r.member_no,
            r.name,
            r.get_section_display(),
            r.item,
            r.points,
            r.happened_on.strftime("%Y-%m-%d"),
            r.cycle_label,
            r.note,
            r.created_by.get_username() if r.created_by else "",
            timezone.localtime(r.created_at).strftime("%Y-%m-%d %H:%M"),
        ])
    return response


@admin.register(PointsRecord)
class PointsRecordAdmin(admin.ModelAdmin):
    list_display = ("member_no", "name", "section", "item", "points",
                    "happened_on", "cycle_name", "created_by")
    list_filter = ("section", "happened_on")
    search_fields = ("member_no", "name", "item", "note")
    ordering = ("-happened_on", "-id")
    readonly_fields = ("created_by", "created_at")
    list_per_page = 50
    actions = (export_points_csv,)
    date_hierarchy = "happened_on"
    list_editable = ("points",)

    fieldsets = (
        ("会员信息", {
            "fields": ("member_no", "name"),
            "description": "会员编号统一小写，如 wdl11111；同一编号多次录入会自动汇总。",
        }),
        ("积分明细", {
            "fields": ("section", "item", "points", "happened_on", "note"),
            "description": "加分填正数，扣分填负数；发生日期决定所属积分周期（每年 9 月 1 日切换）。",
        }),
        ("录入信息", {"fields": ("created_by", "created_at"), "classes": ("collapse",)}),
    )

    def save_model(self, request, obj, form, change):
        if not obj.created_by_id:
            obj.created_by = request.user
        super().save_model(request, obj, form, change)

    @admin.display(description="积分周期")
    def cycle_name(self, obj):
        return obj.cycle_label


# ---- 积分申报审核 ----


class PointsClaimAdminForm(forms.ModelForm):
    class Meta:
        model = PointsClaim
        fields = "__all__"

    def clean(self):
        cleaned = super().clean()
        status = cleaned.get("status")
        if status == "rejected" and not (cleaned.get("review_note") or "").strip():
            self.add_error("review_note", "驳回时请填写驳回原因")
        if status == "approved":
            if not cleaned.get("section"):
                self.add_error("section", "请选择归属版块")
            if not cleaned.get("award_points"):
                self.add_error("award_points", "请确认计入分值")
        return cleaned


class ClaimAttachmentInline(admin.TabularInline):
    model = PointsClaimAttachment
    extra = 0
    can_delete = False
    readonly_fields = ("original_name", "file", "uploaded_at")
    verbose_name = "证明材料"
    verbose_name_plural = "证明材料"


@admin.action(description="导出申报清单 CSV（可用 Excel 打开）")
def export_claims_csv(modeladmin, request, queryset):
    stamp = timezone.localdate().strftime("%Y%m%d")
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="claims_{stamp}.csv"'
    response.write("\ufeff")
    writer = csv.writer(response)
    writer.writerow([
        "申报编号", "姓名", "会员编号", "加分类型", "活动/事项", "发生日期",
        "归属版块", "确认分值", "审核状态", "提交时间", "审核意见",
    ])
    for c in queryset:
        writer.writerow([
            c.number, c.name, c.member_no, c.type_label, c.item,
            c.happened_on.strftime("%Y-%m-%d"), c.get_section_display(),
            c.award_points, c.get_status_display(),
            timezone.localtime(c.created_at).strftime("%Y-%m-%d %H:%M"),
            c.review_note,
        ])
    return response


@admin.register(PointsClaim)
class PointsClaimAdmin(admin.ModelAdmin):
    form = PointsClaimAdminForm
    inlines = (ClaimAttachmentInline,)
    list_display = (
        "number", "name", "member_no", "claim_type_label", "item_brief",
        "award_points", "status_label", "submitted_at",
    )
    list_filter = ("status", "claim_type", "section")
    search_fields = ("number", "name", "member_no", "item")
    ordering = ("-created_at",)
    list_per_page = 30
    date_hierarchy = "created_at"
    actions = (export_claims_csv,)
    readonly_fields = (
        "number", "member_no", "name", "claim_type", "item", "happened_on",
        "note", "created_at", "reviewed_by", "reviewed_at", "linked_record",
    )

    def has_add_permission(self, request):
        # 申报由会员前台提交，后台只做审核，不手工新增
        return False

    fieldsets = (
        ("申报信息", {
            "fields": ("number", "member_no", "name", "claim_type", "item",
                       "happened_on", "note", "created_at"),
            "description": "申报人提交的信息与证明材料，只读；如需更正请退回修改后重新提交。",
        }),
        ("审核处理", {
            "fields": ("status", "section", "award_points", "review_note",
                       "linked_record", "reviewed_by", "reviewed_at"),
            "description": "通过时按确认分值与版块生成一条可溯源积分明细；驳回必须填写原因。",
        }),
    )

    @admin.display(description="加分类型", ordering="claim_type")
    def claim_type_label(self, obj):
        return obj.type_label

    @admin.display(description="事项摘要")
    def item_brief(self, obj):
        return obj.item if len(obj.item) <= 24 else f"{obj.item[:24]}…"

    @admin.display(description="状态", ordering="status")
    def status_label(self, obj):
        return obj.get_status_display()

    @admin.display(description="提交时间", ordering="created_at")
    def submitted_at(self, obj):
        return timezone.localtime(obj.created_at).strftime("%Y-%m-%d %H:%M")

    def save_model(self, request, obj, form, change):
        if obj.status in ("approved", "rejected"):
            obj.reviewed_by = obj.reviewed_by or request.user
            obj.reviewed_at = timezone.now()
        super().save_model(request, obj, form, change)

        # 审核通过且尚未入账：生成积分明细并回链，避免重复入账
        if obj.status == "approved" and not obj.linked_record_id:
            record = PointsRecord.objects.create(
                member_no=obj.member_no,
                name=obj.name,
                section=obj.section,
                item=f"[{obj.number}] {obj.item}",
                points=obj.award_points,
                happened_on=obj.happened_on,
                note=f"积分申报 {obj.number}",
                created_by=request.user,
            )
            obj.linked_record = record
            super().save_model(request, obj, form, change)


# ---- 万能墙实名认证审核 ----


@admin.register(MemberVerification)
class MemberVerificationAdmin(admin.ModelAdmin):
    list_display = ("name", "member_no", "status_label", "review_note", "submitted_at", "reviewed_at")
    list_filter = ("status",)
    search_fields = ("name", "member_no")
    ordering = ("-created_at",)
    list_per_page = 30
    date_hierarchy = "created_at"
    readonly_fields = (
        "member_no", "name", "screenshot", "created_at", "reviewed_by", "reviewed_at",
    )
    actions = ("approve_selected", "reject_selected")

    fieldsets = (
        ("认证信息", {
            "fields": ("member_no", "name", "screenshot", "created_at"),
            "description": "会员前台提交的姓名、会员编号与学信网截图，只读。",
        }),
        ("审核处理", {
            "fields": ("status", "review_note", "reviewed_by", "reviewed_at"),
            "description": "通过后该会员方可在交流墙发帖、留言；驳回请填写原因。",
        }),
    )

    def has_add_permission(self, request):
        # 认证由会员前台提交，后台只做审核，不手工新增
        return False

    @admin.display(description="状态", ordering="status")
    def status_label(self, obj):
        return obj.get_status_display()

    @admin.display(description="提交时间", ordering="created_at")
    def submitted_at(self, obj):
        return timezone.localtime(obj.created_at).strftime("%Y-%m-%d %H:%M")

    def save_model(self, request, obj, form, change):
        if obj.status in (VERIFY_STATUS_APPROVED, VERIFY_STATUS_REJECTED):
            obj.reviewed_by = obj.reviewed_by or request.user
            obj.reviewed_at = timezone.now()
        else:
            obj.reviewed_by = None
            obj.reviewed_at = None
        super().save_model(request, obj, form, change)

    @admin.action(description="通过选中的认证申请")
    def approve_selected(self, request, queryset):
        queryset.update(
            status=VERIFY_STATUS_APPROVED,
            reviewed_by=request.user,
            reviewed_at=timezone.now(),
        )

    @admin.action(description="驳回选中的认证申请")
    def reject_selected(self, request, queryset):
        queryset.update(
            status=VERIFY_STATUS_REJECTED,
            reviewed_by=request.user,
            reviewed_at=timezone.now(),
        )
