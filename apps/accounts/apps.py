from django.apps import AppConfig


class AccountsConfig(AppConfig):
    """账号与角色：二级管理员的分组建模、登录日志与初始化命令。"""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.accounts"
    verbose_name = "账号与角色"

    def ready(self):
        # 注册登录成功 / 失败 / 退出信号处理器
        from . import signals  # noqa: F401
