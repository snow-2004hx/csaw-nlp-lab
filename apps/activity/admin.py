from django.contrib import admin

from .models import Activity


@admin.register(Activity)
class ActivityAdmin(admin.ModelAdmin):
    list_display = ("title", "start_date", "location", "is_published")
    list_filter = ("is_published", "start_date")
    list_editable = ("is_published",)
    search_fields = ("title", "location", "summary", "content")
    date_hierarchy = "start_date"
    ordering = ("-start_date", "-id")
    list_per_page = 30
    fieldsets = (
        ("活动信息", {"fields": ("title", "cover", "start_date", "location", "summary")}),
        ("活动详情", {"fields": ("content", "is_published")}),
    )
