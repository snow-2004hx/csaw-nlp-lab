from django.contrib import admin

from .models import LoginLog


@admin.register(LoginLog)
class LoginLogAdmin(admin.ModelAdmin):
    """登录日志只读列表：只查看与检索，不允许在后台新增、修改或删除。"""

    list_display = ("created_at", "action", "username", "user", "ip", "message")
    list_filter = ("action", "created_at")
    search_fields = ("username", "ip", "message")
    readonly_fields = (
        "user",
        "username",
        "action",
        "ip",
        "user_agent",
        "message",
        "created_at",
    )
    ordering = ("-created_at",)
    list_per_page = 50

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
