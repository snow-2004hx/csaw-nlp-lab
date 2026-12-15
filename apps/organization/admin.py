from django.contrib import admin
from django.utils.html import format_html

from .models import Department, DepartmentMember, Officer


class DepartmentMemberInline(admin.StackedInline):
    """在部门编辑页直接维护本部门干事（纵向卡片，窄屏也可读）。"""

    model = DepartmentMember
    extra = 1
    fields = (
        ("name", "post"),
        "political",
        ("school", "major", "grade"),
        "duty",
        "honors",
        ("photo", "sort", "is_active"),
    )
    ordering = ("sort", "id")
    verbose_name = "部门干事"
    verbose_name_plural = "部门干事（本部门）"


@admin.register(Department)
class DepartmentAdmin(admin.ModelAdmin):
    list_display = ("name", "center", "brief", "sort", "is_active")
    list_filter = ("center", "is_active")
    list_editable = ("sort", "is_active")
    search_fields = ("name", "brief", "intro")
    prepopulated_fields = {"slug": ("name",)}
    ordering = ("sort", "id")
    inlines = (DepartmentMemberInline,)
    fieldsets = (
        ("基本信息", {"fields": ("name", "slug", "center", "brief", "sort", "is_active")}),
        ("内容", {"fields": ("intro", "duties")}),
    )


@admin.register(DepartmentMember)
class DepartmentMemberAdmin(admin.ModelAdmin):
    list_display = ("name", "department", "post", "political", "duty", "school", "grade", "sort", "is_active")
    list_filter = ("department", "is_active")
    list_editable = ("sort", "is_active")
    search_fields = ("name", "school", "major", "post", "duty", "political")
    ordering = ("department__sort", "sort", "id")
    list_per_page = 50
    readonly_fields = ("photo_preview",)
    fieldsets = (
        ("基本信息", {"fields": ("department", "name", "post", "political", "sort", "is_active")}),
        ("院校", {"fields": ("school", "major", "grade")}),
        ("值班安排", {
            "fields": ("duty",),
            "description": "填写值班时段与地点，部门专栏会按此汇总一张值班表；留空则只在名单中显示。",
        }),
        ("一寸照与个人荣誉", {
            "fields": ("photo", "photo_preview", "honors"),
            "description": "照片选填，未上传时前台显示姓氏首字；荣誉每行一条，前台按条列出，建议 2 条以内。",
        }),
    )

    @admin.display(description="照片预览")
    def photo_preview(self, obj):
        if not obj or not obj.photo:
            return "尚未上传，前台显示姓氏首字"
        return format_html(
            '<img src="{}" alt="{}" style="height:140px;width:auto;border-radius:6px;'
            'border:1px solid #d8e0dc;background:#f4f7f5;">',
            obj.photo.url,
            obj.name,
        )


@admin.register(Officer)
class OfficerAdmin(admin.ModelAdmin):
    list_display = ("name", "role", "center", "department", "post", "school", "grade", "sort")
    list_filter = ("center", "department", "role")
    list_editable = ("sort",)
    search_fields = ("name", "school", "post")
    ordering = ("sort", "id")
    list_per_page = 50
    readonly_fields = ("photo_preview",)
    fieldsets = (
        ("基本信息", {"fields": ("name", "gender", "political", "sort")}),
        ("岗位", {"fields": ("role", "center", "department", "post", "presidium_title")}),
        ("院校", {"fields": ("school", "major", "grade")}),
        ("一寸照与个人荣誉", {
            "fields": ("photo", "photo_preview", "honors"),
            "description": "照片用于组织架构页（主席团）与部门专栏页（部门负责人）；荣誉每行一条，前台按条列出。",
        }),
    )

    @admin.display(description="照片预览")
    def photo_preview(self, obj):
        if not obj or not obj.photo:
            return "尚未上传，前台显示姓氏首字"
        return format_html(
            '<img src="{}" alt="{}" style="height:140px;width:auto;border-radius:6px;'
            'border:1px solid #d8e0dc;background:#f4f7f5;">',
            obj.photo.url,
            obj.name,
        )
