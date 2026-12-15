from django.conf import settings
from django.db import models


class LoginLog(models.Model):
    """后台登录日志：记录登录成功、失败与退出登录轨迹。"""

    ACTIONS = [
        ("login_success", "登录成功"),
        ("login_failed", "登录失败"),
        ("logout", "退出登录"),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        verbose_name="账号",
    )
    username = models.CharField("登录名", max_length=150, blank=True)
    action = models.CharField("事件", max_length=16, choices=ACTIONS, db_index=True)
    ip = models.CharField("IP 地址", max_length=45, blank=True)
    user_agent = models.CharField("浏览器标识", max_length=255, blank=True)
    message = models.CharField("备注", max_length=255, blank=True)
    created_at = models.DateTimeField("时间", auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        verbose_name = "登录日志"
        verbose_name_plural = "登录日志"

    def __str__(self):
        return f"{self.get_action_display()} · {self.username or '-'} · {self.created_at:%Y-%m-%d %H:%M}"
