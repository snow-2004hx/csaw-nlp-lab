from django.apps import AppConfig


class MemberConfig(AppConfig):
    name = "apps.member"
    verbose_name = "会员与积分"

    def ready(self):
        # 注册申报附件删除时清理磁盘文件的信号
        from . import signals  # noqa: F401
