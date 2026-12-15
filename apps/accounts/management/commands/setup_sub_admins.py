"""初始化/校准二级管理员账号。

设计：不新增角色表，直接用 Django 自带的「组 + 模型权限」做 RBAC——
超级管理员 WDL（原 HXF）不动；两个二级账号各自只挂一个组，进后台只能看到本板块的模型。

用法：
    python manage.py setup_sub_admins                # 首次创建（XCB / Csaw@Demo26、ZZB / Csaw@Demo26）
    python manage.py setup_sub_admins --password 你的密码
    python manage.py setup_sub_admins --reset-password # 已存在也强制重置密码
可重复执行：组权限会被校准为下表，账号不会重复创建、也不会误改超级管理员。
"""
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.core.management.base import BaseCommand
from django.db import transaction

User = get_user_model()

# 板块 -> 允许的模型与动作
# 说明：二级管理员一律不给越权动作，也不碰 organization / auth。
# models 每项为 (app_label, model_name) 或 (app_label, model_name, actions)；
# 写第三项时按该模型单独指定动作，不写则沿用本组 actions。
GROUP_RULES = {
    "宣传部管理员": {
        "desc": "内容发布（资讯文章 / 活动 / 交流墙帖 / 墙帖跟帖）",
        "models": (
            ("news", "newsarticle"),
            ("activity", "activity"),
            # 墙帖与跟帖由前台会员提交：宣传部只查看 / 隐藏 / 删除，不给手工新增
            ("gallery", "wallpost", ("view", "change", "delete")),
            ("gallery", "wallcomment", ("view", "change", "delete")),
        ),
        "actions": ("view", "add", "change", "delete"),
    },
    "组织部管理员": {
        "desc": "会员与积分（会员登记信息 / 积分记录 / 墙友认证）+ 共治建议",
        "models": (
            ("member", "memberregistration"),
            ("member", "pointsrecord"),
            # 积分申报由前台提交：组织部只审核（查看/修改），不给新增和删除
            ("member", "pointsclaim", ("view", "change")),
            # 墙友认证由前台提交：组织部只核验（查看/改状态与意见），不给新增和删除
            ("member", "memberverification", ("view", "change")),
            # 建议由组织部归口办理：只给查看与修改（答复/改状态），不给新增和删除
            ("governance", "suggestion", ("view", "change")),
        ),
        # 会员数据不给删除权限，删除仍归超级管理员
        "actions": ("view", "add", "change"),
    },
    "志愿服务部管理员": {
        "desc": "青年活动报名（活动发布 / 报名名单与签到）",
        "models": (
            # 活动支持发布/编辑/取消（软取消），不授予删除；删除仍归超级管理员
            ("events", "event", ("view", "add", "change")),
            # 报名记录由前台提交：只给查看与修改（签到标记），不给手工新增和删除
            ("events", "enrollment", ("view", "change")),
        ),
        "actions": ("view", "add", "change", "delete"),
    },
}

# 账号 -> (所属组, 姓名, 初始密码)
ACCOUNTS = (
    ("XCB", "宣传部管理员", "宣传部", "Csaw@Demo26"),
    ("ZZB", "组织部管理员", "组织部", "Csaw@Demo26"),
    ("ZYFWB", "志愿服务部管理员", "志愿服务部", "Csaw@Demo26"),
)

# 早期版本用过的小写账号：命令自动改名并重设密码，不会新建重复账号
LEGACY_USERNAMES = {"XCB": "xcb", "ZZB": "zzb"}


class Command(BaseCommand):
    help = "创建/校准两个二级管理员账号（宣传部、组织部），仅授予各自板块的模型权限"

    def add_arguments(self, parser):
        parser.add_argument(
            "--password",
            default=None,
            help="统一指定两个二级账号的密码（默认用各自内置密码）",
        )
        parser.add_argument(
            "--reset-password",
            action="store_true",
            help="账号已存在时也把密码重置（默认不覆盖已有密码）",
        )

    @transaction.atomic
    def handle(self, *args, **options):
        password = options["password"]
        reset = options["reset_password"]

        groups = {}
        for name, rule in GROUP_RULES.items():
            group, created = Group.objects.get_or_create(name=name)
            perms = []
            missing = []
            for entry in rule["models"]:
                app_label, model_name = entry[0], entry[1]
                actions = entry[2] if len(entry) > 2 else rule["actions"]
                for action in actions:
                    codename = f"{action}_{model_name}"
                    perm = Permission.objects.filter(
                        content_type__app_label=app_label, codename=codename
                    ).first()
                    if perm:
                        perms.append(perm)
                    else:
                        missing.append(f"{app_label}.{codename}")
            group.permissions.set(perms)
            groups[name] = group
            flag = "新建" if created else "更新"
            self.stdout.write(
                f"[组] {flag}「{name}」· {rule['desc']} · 授权 {len(perms)} 项"
            )
            if missing:
                self.stdout.write(self.style.WARNING(f"     缺失权限（模型未注册？）：{missing}"))

        for username, group_name, real_name, default_pwd in ACCOUNTS:
            pwd = password or default_pwd
            user = User.objects.filter(username=username).first()

            # 兼容早期小写账号：改名而不是新建，避免两个账号同时存在
            renamed_from = ""
            if user is None:
                legacy = LEGACY_USERNAMES.get(username)
                legacy_user = User.objects.filter(username=legacy).first() if legacy else None
                if legacy_user and not legacy_user.is_superuser:
                    legacy_user.username = username
                    legacy_user.save(update_fields=["username"])
                    user = legacy_user
                    renamed_from = legacy

            created = user is None
            if created:
                user = User(username=username, first_name=real_name)
                user.set_password(pwd)
            elif user.is_superuser:
                self.stdout.write(
                    self.style.WARNING(f"[账号] {username} 是超级管理员，跳过，不做任何改动")
                )
                continue
            elif renamed_from or reset:
                user.set_password(pwd)

            user.is_staff = True
            user.is_active = True
            user.is_superuser = False
            user.save()
            user.groups.set([groups[group_name]])
            if created:
                state = "新建"
            elif renamed_from:
                state = f"由 {renamed_from} 改名，密码已按要求设置"
            elif reset:
                state = "密码已重置"
            else:
                state = "已存在/已校准"
            self.stdout.write(
                self.style.SUCCESS(
                    f"[账号] {username}（{real_name}）· 组「{group_name}」· {state}"
                )
            )

        self.stdout.write("")
        self.stdout.write(self.style.SUCCESS("完成。二级账号只能进入各自板块，超级管理员权限未改动。"))
        self.stdout.write("账号与初始密码：XCB / Csaw@Demo26 ，ZZB / Csaw@Demo26 ，ZYFWB / Csaw@Demo26（首次登录后请自行更换）。")
