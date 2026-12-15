"""历史图片由无损 PNG 重编码为压缩 JPEG 后，同步更新数据库里的文件路径。

背景：乡愁照片与新闻封面原先存成了体积很大的 PNG（单张近 1MB），
本次统一压成长边 1200px 的 JPEG。图片文件换成 .jpg 后，数据库 ImageField
里记录的相对路径也要跟着改，否则前台会找不到图。

用法：
    python manage.py relink_media            # 实际更新
    python manage.py relink_media --dry-run # 只打印将改动的记录，不写库

可重复执行：已经指向新路径的记录不会被重复改动；旧路径在库中不存在时自动跳过。
"""
from django.core.management.base import BaseCommand

from apps.gallery.models import SceneryPhoto
from apps.news.models import NewsArticle

# (模型, 字段名, 旧相对路径, 新相对路径)
RENAMES = [
    (
        SceneryPhoto, "image",
        "gallery/scenery/天生三桥驿站.png", "gallery/scenery/天生三桥驿站.jpg",
    ),
    (
        SceneryPhoto, "image",
        "gallery/scenery/武隆仙女山.png", "gallery/scenery/武隆仙女山.jpg",
    ),
    (
        SceneryPhoto, "image",
        "gallery/scenery/飞天之吻.png", "gallery/scenery/飞天之吻.jpg",
    ),
    (
        SceneryPhoto, "image",
        "gallery/scenery/武隆寺院坪.png", "gallery/scenery/武隆寺院坪.jpg",
    ),
    (
        NewsArticle, "cover",
        "news/cover/换届文件.png", "news/cover/换届文件.jpg",
    ),
]


class Command(BaseCommand):
    help = "把历史 PNG 图片路径更新为压缩后的 JPEG 路径"

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run", action="store_true",
            help="只打印将改动的记录，不写入数据库",
        )

    def handle(self, *args, **options):
        dry_run = options["dry_run"]
        changed = 0
        for model, field, old, new in RENAMES:
            qs = model.objects.filter(**{field: old})
            count = qs.count()
            if count == 0:
                self.stdout.write(f"  · 跳过（无旧路径记录）：{old}")
                continue
            self.stdout.write(f"  · {model._meta.model_name}：{old} → {new}（{count} 条）")
            if not dry_run:
                qs.update(**{field: new})
            changed += count

        if dry_run:
            self.stdout.write(self.style.WARNING(f"[dry-run] 预计更新 {changed} 条，未写库"))
        else:
            self.stdout.write(self.style.SUCCESS(f"完成，共更新 {changed} 条图片路径"))
