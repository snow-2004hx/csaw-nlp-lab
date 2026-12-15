"""旧乡愁影像收口回归与保留模型的校验测试。

旧影像帖（SceneryPhoto）与跟帖（GalleryComment）数据保留在库，前台列表/详情、
后台入口均已收起；本文件只断言：旧详情直连 404、旧后台不暴露，以及模型自带的
校验、媒体派生与唯一约束仍然成立。交流墙（WallPost / WallComment）流程见 test_wall.py。
"""

from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse

from apps.gallery.models import GalleryPostLike, SceneryPhoto
from csaw_web.validators import MAX_VIDEO_MB, validate_video


class ArchiveOfflineTests(TestCase):
    """旧影像前台与后台入口已收起，数据保留可查。"""

    def test_old_photo_detail_is_404(self):
        photo = SceneryPhoto.objects.create(
            title="已下线影像", category="voice", image="gallery/scenery/demo.jpg",
        )
        resp = self.client.get(reverse("gallery:detail", args=[photo.pk]))
        self.assertEqual(resp.status_code, 404)

    def test_old_gallery_admin_not_registered(self):
        from django.contrib.auth import get_user_model

        su = get_user_model().objects.create_superuser(
            username="admin_archive", password="secret123",
        )
        self.client.force_login(su)
        # 旧影像帖 / 跟帖的后台 admin 已注销，对应路径不再提供
        self.assertEqual(
            self.client.get("/admin/gallery/sceneryphoto/").status_code, 404
        )
        self.assertEqual(
            self.client.get("/admin/gallery/gallerycomment/").status_code, 404
        )


class GalleryMediaModelTests(TestCase):
    """旧影像模型自带的媒体校验与派生字段（模型仍在，供历史数据与日后恢复）。"""

    def test_validator_rejects_bad_extension(self):
        f = SimpleUploadedFile("clip.avi", b"")
        with self.assertRaises(ValidationError):
            validate_video(f)

    def test_validator_rejects_oversized_video(self):
        f = SimpleUploadedFile("clip.mp4", b"x")
        f.size = (MAX_VIDEO_MB + 1) * 1024 * 1024
        with self.assertRaises(ValidationError):
            validate_video(f)

    def test_validator_accepts_mp4_and_mov(self):
        for ext in ("mp4", "mov"):
            validate_video(SimpleUploadedFile(f"clip.{ext}", b"x"))

    def test_clean_requires_one_media(self):
        post = SceneryPhoto(title="什么都没传")
        with self.assertRaises(ValidationError):
            post.clean()

    def test_clean_rejects_both_image_and_video(self):
        post = SceneryPhoto(title="图文视频同时传", image="a.jpg", video="b.mp4")
        with self.assertRaises(ValidationError):
            post.clean()

    def test_derived_media_kind_and_cover(self):
        photo = SceneryPhoto.objects.create(title="图片帖", image="gallery/scenery/a.jpg")
        self.assertFalse(photo.is_video)
        self.assertEqual(photo.cover_image.name, "gallery/scenery/a.jpg")

        video = SceneryPhoto.objects.create(title="视频帖", video="gallery/video/v.mp4")
        self.assertTrue(video.is_video)
        self.assertIsNone(video.cover_image)
        video.cover = "gallery/scenery/c.jpg"
        self.assertEqual(video.cover_image.name, "gallery/scenery/c.jpg")


class GalleryLikeModelTests(TestCase):
    """旧影像主帖点赞的唯一约束（模型保留）。"""

    def test_unique_constraint_prevents_duplicate_like(self):
        photo = SceneryPhoto.objects.create(
            title="点赞帖", category="voice", image="gallery/scenery/demo.jpg",
        )
        GalleryPostLike.objects.create(photo=photo, member_no="wdl00003")
        with self.assertRaises(Exception):
            GalleryPostLike.objects.create(photo=photo, member_no="wdl00003")
