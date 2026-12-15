from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "把超级管理员账号改名（默认 HXF → WDL），密码与权限保持不变，可重复执行。"

    def add_arguments(self, parser):
        parser.add_argument("--old", default="HXF", help="原账号名，默认 HXF")
        parser.add_argument("--new", default="WDL", help="新账号名，默认 WDL")

    def handle(self, *args, **options):
        User = get_user_model()
        old = options["old"].strip()
        new = options["new"].strip()

        if not old or not new:
            self.stderr.write("账号名不能为空")
            return

        source = User.objects.filter(username=old).first()
        if source is None:
            target = User.objects.filter(username=new).first()
            if target is not None:
                state = "超级管理员" if target.is_superuser else "非超级管理员"
                self.stdout.write(self.style.SUCCESS(
                    f"账号已是 {new}（{state}），无需改动。"
                ))
            else:
                self.stderr.write(f"找不到账号 {old}，也没有 {new}，未做任何改动。")
            return

        if not source.is_superuser:
            self.stderr.write(f"{old} 不是超级管理员，已停止，避免误改普通账号。")
            return

        if User.objects.filter(username=new).exists():
            self.stderr.write(f"{new} 已存在，未做改名，请人工确认后处理。")
            return

        source.username = new
        source.save(update_fields=["username"])
        self.stdout.write(self.style.SUCCESS(
            f"已改名：{old} → {new}，密码、权限与所属组保持不变。"
        ))
