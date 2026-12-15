"""清理未被数据库记录引用的孤儿媒体文件。

申报材料、封面图、人员照等物理文件，在对应记录删除后可能残留在 media 目录。
本命令遍历 MEDIA_ROOT，把磁盘文件与各模型 FileField / ImageField 记录的相对路径
逐一比对，列出无引用文件；默认只打印不删除，加 ``--apply`` 才真正删除。

用法：
    python manage.py prune_orphan_media            # 只列出孤儿文件（dry-run）
    python manage.py prune_orphan_media --apply    # 删除孤儿文件

可重复执行；建议上线前先 dry-run 核对清单，再结合服务器端媒体比对（#39）后执行。
"""
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand

from apps.member.models import PointsClaimAttachment
from apps.gallery.models import SceneryPhoto
from apps.news.models import NewsArticle
from apps.activity.models import Activity
from apps.events.models import Event
from apps.organization.models import DepartmentMember, Officer

# (模型, 文件字段名)：覆盖所有上传到 media 的附件与图片
REFERENCED_FIELDS = [
    (PointsClaimAttachment, "file"),
    (SceneryPhoto, "image"),
    (NewsArticle, "cover"),
    (Activity, "cover"),
    (Event, "cover"),
    (DepartmentMember, "photo"),
    (Officer, "photo"),
]


class Command(BaseCommand):
    help = "列出并（可选）清理未被数据库引用的孤儿媒体文件"

    def add_arguments(self, parser):
        parser.add_argument(
            "--apply", action="store_true",
            help="实际删除孤儿文件；不加则只列出（dry-run）",
        )

    def handle(self, *args, **options):
        apply_delete = options["apply"]
        media_root = Path(settings.MEDIA_ROOT)
        if not media_root.exists():
            self.stdout.write(self.style.WARNING("media 目录不存在，无需清理"))
            return

        # 收集数据库中仍被引用的相对路径（POSIX 风格）
        referenced = set()
        for model, field in REFERENCED_FIELDS:
            for value in model.objects.values_list(field, flat=True):
                if value:
                    referenced.add(str(value).replace("\\", "/").lstrip("/"))

        orphans = []
        for path in media_root.rglob("*"):
            if not path.is_file():
                continue
            rel = path.relative_to(media_root).as_posix()
            # 跳过以下划线开头的归档/备份目录，避免误删历史存档
            if any(part.startswith("_") for part in path.relative_to(media_root).parts):
                continue
            if rel not in referenced:
                orphans.append(path)

        if not orphans:
            self.stdout.write(self.style.SUCCESS("未发现孤儿媒体文件"))
            return

        self.stdout.write(f"共发现 {len(orphans)} 个未被引用的媒体文件：")
        for path in orphans:
            rel = path.relative_to(media_root).as_posix()
            size_kb = path.stat().st_size / 1024
            self.stdout.write(f"  · {rel}（{size_kb:.1f} KB）")

        if apply_delete:
            for path in orphans:
                path.unlink()
            self.stdout.write(self.style.SUCCESS(f"已删除 {len(orphans)} 个孤儿文件"))
        else:
            self.stdout.write(self.style.WARNING("[dry-run] 未删除任何文件；确认清单无误后加 --apply 执行"))
