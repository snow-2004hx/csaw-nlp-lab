"""认证信号接线：把登录成功、失败与退出动作写入登录日志。"""

from django.contrib.auth import get_user_model
from django.contrib.auth.signals import (
    user_logged_in,
    user_logged_out,
    user_login_failed,
)
from django.dispatch import receiver

from .models import LoginLog


def _client_ip(request):
    if request is None:
        return ""
    # 经 Nginx 反代时取 X-Forwarded-For 第一段，否则回退直连地址
    xff = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if xff:
        return xff.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR", "") or ""


def _user_agent(request):
    if request is None:
        return ""
    return (request.META.get("HTTP_USER_AGENT", "") or "")[:255]


def _username_of(user):
    if not user:
        return ""
    field = get_user_model().USERNAME_FIELD
    return str(getattr(user, field, "") or "")


@receiver(user_logged_in)
def log_login_success(sender, request, user, **kwargs):
    LoginLog.objects.create(
        user=user,
        username=_username_of(user),
        action="login_success",
        ip=_client_ip(request),
        user_agent=_user_agent(request),
    )


@receiver(user_login_failed)
def log_login_failed(sender, credentials, request=None, **kwargs):
    username = ""
    if isinstance(credentials, dict):
        username = str(credentials.get("username") or credentials.get("email") or "")[:150]
    LoginLog.objects.create(
        user=None,
        username=username,
        action="login_failed",
        ip=_client_ip(request),
        user_agent=_user_agent(request),
        message="账号或密码错误",
    )


@receiver(user_logged_out)
def log_logout(sender, request, user, **kwargs):
    authenticated = bool(user and getattr(user, "is_authenticated", False))
    LoginLog.objects.create(
        user=user if authenticated else None,
        username=_username_of(user) if authenticated else "",
        action="logout",
        ip=_client_ip(request),
        user_agent=_user_agent(request),
    )
