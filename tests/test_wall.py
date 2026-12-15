"""万能墙：实名权限分层、分区过滤、发帖/评论/点赞与认证提交流程。"""

import io
import tempfile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from apps.gallery.models import (
    WallComment,
    WallCommentLike,
    WallPost,
    WallPostLike,
)
from apps.member.models import (
    MemberRegistration,
    MemberVerification,
    VERIFY_STATUS_APPROVED,
)


def _make_member(no, name, phone, **kwargs):
    return MemberRegistration.objects.create(
        name=name, member_no=no, phone=phone, school="测试大学",
        status="active", gender="male", town="武隆", graduation_year=2028,
        political="league", join_return="yes", **kwargs,
    )


def _png_file(name="a.png"):
    buf = io.BytesIO()
    Image.new("RGB", (1, 1), (255, 255, 255)).save(buf, "PNG")
    buf.seek(0)
    return SimpleUploadedFile(name, buf.getvalue(), content_type="image/png")


class WallBrowseTests(TestCase):
    def setUp(self):
        self.a = _make_member("wdl00001", "甲同学", "13800000001")
        WallPost.objects.create(
            title="找同校武隆老乡", section="find-folks", body="有没有同在重庆的老乡",
            member_no="wdl00001", name="甲同学", school="测试大学",
        )

    def test_guest_can_browse_wall(self):
        resp = self.client.get(reverse("gallery:index"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "找同校武隆老乡")

    def test_detail_renders_for_guest(self):
        post = WallPost.objects.get(title="找同校武隆老乡")
        resp = self.client.get(reverse("gallery:wall_detail", args=[post.pk]))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "找同校武隆老乡")
        self.assertContains(resp, "有没有同在重庆的老乡")

    def test_card_shows_member_no_views_total_and_expand(self):
        WallPost.objects.create(
            title="长文测试帖", section="life", body="学" * 120,
            member_no="wdl00001", name="甲同学", school="测试大学",
            major_grade="智能科学与技术 本科2024级", town="白马镇", view_count=7,
        )
        resp = self.client.get(reverse("gallery:index"))
        self.assertEqual(resp.context["wall_total"], 2)
        # 前台显示会员编号与「专业 年级」，不暴露实名、镇街与学历前缀
        self.assertNotContains(resp, "甲同学")
        self.assertNotContains(resp, "白马镇")
        self.assertNotContains(resp, "本科")
        self.assertContains(resp, "智能科学与技术 2024级")
        self.assertContains(resp, "wdl00001")
        self.assertContains(resp, "wall-desc-toggle")
        self.assertContains(resp, "data-full")

    def test_gender_display_maps_code_to_label(self):
        self.assertEqual(WallPost(gender="male").gender_display, "男")
        self.assertEqual(WallPost(gender="female").gender_display, "女")
        self.assertEqual(WallPost(gender="").gender_display, "")
        self.assertEqual(WallPost(gender="other").gender_display, "")

    def test_detail_shows_member_no_gender_major(self):
        p = WallPost.objects.create(
            title="性别帖", section="study", body="x",
            member_no="wdl00007", name="甲同学",
            major_grade="智能科学与技术 2024级", gender="female",
        )
        resp = self.client.get(reverse("gallery:wall_detail", args=[p.pk]))
        self.assertContains(resp, "wdl00007")
        self.assertContains(resp, "女")
        self.assertContains(resp, "智能科学与技术 2024级")

    def test_major_only_strips_grade_segment(self):
        cases = {
            "智能科学与技术 本科2024级": "智能科学与技术",
            "物联网 本科2023级": "物联网",
            "本科2024级": "",
            "": "",
        }
        for raw, expected in cases.items():
            post = WallPost(
                title="t", section="life", body="b", member_no="wdl00001",
                name="甲", school="测试大学", major_grade=raw, town="白马镇",
            )
            self.assertEqual(post.major_only, expected, raw)

    def test_major_grade_display_keeps_major_and_year(self):
        cases = {
            "智能科学与技术 本科2024级": "智能科学与技术 2024级",
            "物联网 本科2023级": "物联网 2023级",
            "本科2024级": "2024级",
            "无": "",
            "/": "",
            "": "",
        }
        for raw, expected in cases.items():
            post = WallPost(
                title="t", section="life", body="b", member_no="wdl00001",
                name="甲", school="测试大学", major_grade=raw,
            )
            self.assertEqual(post.major_grade_display, expected, raw)

    def test_guest_gets_guide_on_new_post_page(self):
        resp = self.client.get(reverse("gallery:wall_new"))
        self.assertEqual(resp.status_code, 200)
        self.assertIsNone(resp.context["form"])
        self.assertContains(resp, "实名认证")

    def test_guest_post_is_rejected(self):
        resp = self.client.post(reverse("gallery:wall_new"), {
            "title": "游客发帖", "section": "bubble", "body": "不该入库",
            "website": "", "ts": "",
        })
        self.assertEqual(WallPost.objects.count(), 1)
        self.assertContains(resp, "实名认证")


class WallPermissionTests(TestCase):
    def setUp(self):
        self.active = _make_member("wdl00001", "测试同学", "13800000001")
        self.other = _make_member("wdl00003", "另一位同学", "13800000003")
        self.post = WallPost.objects.create(
            title="权限测试帖", section="study", body="正文内容",
            member_no="wdl00001", name="测试同学",
        )
        self.comment = WallComment.objects.create(
            post=self.post, member_no="wdl00001", name="测试同学", body="主帖作者留言",
        )

    def _session(self, member):
        session = self.client.session
        session["gallery_verified"] = {"member_no": member.member_no, "name": member.name}
        session.save()

    def _approve(self, member):
        MemberVerification.objects.create(
            member_no=member.member_no, name=member.name, screenshot="",
            status=VERIFY_STATUS_APPROVED,
        )

    def test_verified_session_but_unapproved_still_blocked(self):
        self._session(self.active)
        # 仅有会员核验、未通过墙友认证：仍进入引导页
        resp = self.client.get(reverse("gallery:wall_new"))
        self.assertIsNone(resp.context["form"])

        resp = self.client.post(reverse("gallery:wall_new"), {
            "title": "未认证发帖", "section": "bubble", "body": "不该入库",
            "website": "", "ts": "",
        })
        self.assertEqual(WallPost.objects.filter(title="未认证发帖").count(), 0)

        # 点赞 403
        resp = self.client.post(reverse("gallery:wall_like_post", args=[self.post.pk]))
        self.assertEqual(resp.status_code, 403)
        self.assertEqual(WallPostLike.objects.count(), 0)

        # 留言不落库
        self.client.post(reverse("gallery:wall_detail", args=[self.post.pk]), {
            "action": "comment", "body": "未认证留言", "website": "", "ts": "",
        })
        self.assertEqual(WallComment.objects.filter(body="未认证留言").count(), 0)

    def test_approved_member_posts_comment_and_likes(self):
        self._session(self.active)
        self._approve(self.active)
        self._session(self.other)
        self._approve(self.other)

        # 另一位同学发帖
        self.client.session["gallery_verified"] = {
            "member_no": self.other.member_no, "name": self.other.name,
        }
        self.client.session.save()
        resp = self.client.post(reverse("gallery:wall_new"), {
            "title": "实习内推求助", "section": "intern", "body": "求一份暑假实习线索",
            "website": "", "ts": "",
        })
        self.assertEqual(WallPost.objects.count(), 2)
        new_post = WallPost.objects.get(title="实习内推求助")
        self.assertRedirects(resp, new_post.get_absolute_url())
        self.assertEqual(new_post.member_no, "wdl00003")
        self.assertEqual(new_post.name, "另一位同学")

        # 另一位同学给主帖点赞
        like_url = reverse("gallery:wall_like_post", args=[self.post.pk])
        resp = self.client.post(like_url)
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.json()["liked"])
        self.assertEqual(resp.json()["count"], 1)

        resp = self.client.post(like_url)
        self.assertFalse(resp.json()["liked"])
        self.assertEqual(resp.json()["count"], 0)

        # 另一位同学留言并给主帖作者留言点赞
        detail_url = reverse("gallery:wall_detail", args=[self.post.pk])
        resp = self.client.post(detail_url, {
            "action": "comment", "body": "帮顶一下", "website": "", "ts": "",
        })
        self.assertRedirects(resp, detail_url + "#comments")
        self.assertEqual(WallComment.objects.filter(body="帮顶一下").count(), 1)

        cmt = WallComment.objects.get(body="主帖作者留言")
        resp = self.client.post(reverse("gallery:wall_like_comment", args=[cmt.pk]))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["count"], 1)
        self.assertEqual(WallCommentLike.objects.count(), 1)

    def test_cannot_like_own_comment(self):
        self._session(self.active)
        self._approve(self.active)
        resp = self.client.post(
            reverse("gallery:wall_like_comment", args=[self.comment.pk]),
        )
        self.assertEqual(resp.status_code, 403)
        self.assertEqual(WallCommentLike.objects.count(), 0)

    def test_author_can_delete_own_post_cascades(self):
        self._session(self.active)
        self._approve(self.active)
        # 他人留言、主帖点赞、跟帖点赞：随主帖一并物理删除
        WallComment.objects.create(
            post=self.post, member_no="wdl00003", name="另一位同学", body="别人留言",
        )
        WallPostLike.objects.create(post=self.post, member_no="wdl00003")
        WallCommentLike.objects.create(comment=self.comment, member_no="wdl00003")

        resp = self.client.post(reverse("gallery:wall_delete_post", args=[self.post.pk]))
        self.assertRedirects(resp, reverse("gallery:index"))
        self.assertEqual(WallPost.objects.count(), 0)
        self.assertEqual(WallComment.objects.count(), 0)
        self.assertEqual(WallPostLike.objects.count(), 0)
        self.assertEqual(WallCommentLike.objects.count(), 0)

    def test_cannot_delete_others_post(self):
        self._session(self.other)
        self._approve(self.other)
        resp = self.client.post(reverse("gallery:wall_delete_post", args=[self.post.pk]))
        self.assertEqual(resp.status_code, 403)
        self.assertTrue(WallPost.objects.filter(pk=self.post.pk).exists())

    def test_guest_cannot_delete_post(self):
        resp = self.client.post(reverse("gallery:wall_delete_post", args=[self.post.pk]))
        self.assertEqual(resp.status_code, 403)
        self.assertTrue(WallPost.objects.filter(pk=self.post.pk).exists())

    def test_author_can_delete_own_comment(self):
        self._session(self.active)
        self._approve(self.active)
        WallCommentLike.objects.create(comment=self.comment, member_no="wdl00003")

        resp = self.client.post(
            reverse("gallery:wall_delete_comment", args=[self.comment.pk]),
        )
        self.assertRedirects(
            resp, reverse("gallery:wall_detail", args=[self.post.pk]) + "#comments",
        )
        self.assertEqual(WallComment.objects.count(), 0)
        self.assertEqual(WallCommentLike.objects.count(), 0)

    def test_cannot_delete_others_comment(self):
        self._session(self.other)
        self._approve(self.other)
        resp = self.client.post(
            reverse("gallery:wall_delete_comment", args=[self.comment.pk]),
        )
        self.assertEqual(resp.status_code, 403)
        self.assertTrue(WallComment.objects.filter(pk=self.comment.pk).exists())

    def test_reply_links_to_top_comment_and_snapshots_no(self):
        self._session(self.other)
        self._approve(self.other)
        detail_url = reverse("gallery:wall_detail", args=[self.post.pk])
        resp = self.client.post(detail_url, {
            "action": "comment", "reply_to": str(self.comment.pk),
            "body": "回复楼主", "website": "", "ts": "",
        })
        self.assertRedirects(resp, detail_url + "#comments")
        reply = WallComment.objects.get(body="回复楼主")
        self.assertEqual(reply.parent_id, self.comment.pk)
        self.assertTrue(reply.is_reply)
        self.assertEqual(reply.reply_no, self.comment.member_no)
        self.assertEqual(reply.reply_display, self.comment.member_no)

        resp = self.client.get(detail_url)
        tree = resp.context["comment_tree"]
        self.assertEqual(len(tree), 1)
        top, replies = tree[0]
        self.assertEqual(top.pk, self.comment.pk)
        self.assertEqual([r.pk for r in replies], [reply.pk])
        self.assertContains(resp, "回复 " + self.comment.member_no)

    def test_reply_to_reply_anchors_to_top(self):
        self._session(self.other)
        self._approve(self.other)
        r1 = WallComment.objects.create(
            post=self.post, member_no="wdl00003", name="另一位同学",
            body="第一条回复", parent=self.comment,
        )
        detail_url = reverse("gallery:wall_detail", args=[self.post.pk])
        self.client.post(detail_url, {
            "action": "comment", "reply_to": str(r1.pk),
            "body": "接第一条", "website": "", "ts": "",
        })
        r2 = WallComment.objects.get(body="接第一条")
        # 回复一条回复时，仍归到同一顶层评论之下
        self.assertEqual(r2.parent_id, self.comment.pk)
        self.assertEqual(r2.reply_no, r1.member_no)

    def test_delete_top_comment_removes_replies(self):
        WallComment.objects.create(
            post=self.post, member_no="wdl00003", name="另一位同学",
            body="回复甲", parent=self.comment,
        )
        WallComment.objects.create(
            post=self.post, member_no="wdl00003", name="另一位同学",
            body="回复乙", parent=self.comment,
        )
        self._session(self.active)
        self._approve(self.active)
        self.client.post(
            reverse("gallery:wall_delete_comment", args=[self.comment.pk]),
        )
        self.assertEqual(WallComment.objects.count(), 0)

    def test_reply_to_missing_comment_rejected(self):
        self._session(self.other)
        self._approve(self.other)
        self.client.post(reverse("gallery:wall_detail", args=[self.post.pk]), {
            "action": "comment", "reply_to": "999999",
            "body": "不该入库", "website": "", "ts": "",
        })
        self.assertEqual(WallComment.objects.filter(body="不该入库").count(), 0)

    @override_settings(MEDIA_ROOT=tempfile.gettempdir())
    def test_delete_post_removes_uploaded_files(self):
        self._session(self.active)
        self._approve(self.active)
        post = WallPost.objects.create(
            title="带图待删帖", section="bubble", body="图文",
            member_no="wdl00001", name="测试同学", image=_png_file("wall_a.png"),
        )
        self.assertTrue(post.image.storage.exists(post.image.name))

        resp = self.client.post(reverse("gallery:wall_delete_post", args=[post.pk]))
        self.assertRedirects(resp, reverse("gallery:index"))
        self.assertFalse(WallPost.objects.filter(pk=post.pk).exists())
        self.assertFalse(post.image.storage.exists(post.image.name))


class WallSectionAndVisibilityTests(TestCase):
    def setUp(self):
        self.a = _make_member("wdl00001", "甲同学", "13800000001")
        self.study = WallPost.objects.create(
            title="考研经验交流", section="study", body="备考心得",
            member_no="wdl00001", name="甲同学",
        )
        self.life = WallPost.objects.create(
            title="拼车回家", section="life", body="月底回武隆",
            member_no="wdl00001", name="甲同学",
        )
        self.hidden = WallPost.objects.create(
            title="应下架帖", section="bubble", body="违规内容",
            member_no="wdl00001", name="甲同学", is_hidden=True,
        )

    def test_section_filter(self):
        resp = self.client.get(reverse("gallery:index") + "?sec=study")
        titles = [p.title for p in resp.context["wall_page_obj"]]
        self.assertIn("考研经验交流", titles)
        self.assertNotIn("拼车回家", titles)

    def test_hidden_post_excluded_from_list_and_detail(self):
        resp = self.client.get(reverse("gallery:index"))
        titles = [p.title for p in resp.context["wall_page_obj"]]
        self.assertNotIn("应下架帖", titles)

        resp = self.client.get(reverse("gallery:wall_detail", args=[self.hidden.pk]))
        self.assertEqual(resp.status_code, 404)


@override_settings(MEDIA_ROOT=tempfile.gettempdir())
class VerifySubmitTests(TestCase):
    def setUp(self):
        self.member = _make_member("wdl00001", "测试同学", "13800000001")

    def test_verify_page_renders_form(self):
        resp = self.client.get(reverse("member:verify"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "学信网截图")

    def test_matching_submit_creates_pending_record(self):
        shot = _png_file("xuexin.png")
        resp = self.client.post(reverse("member:verify"), {
            "name": "测试同学", "member_no": "wdl00001",
            "screenshot": shot, "website": "", "ts": "",
        })
        self.assertRedirects(resp, reverse("member:verify") + "?done=wdl00001")
        record = MemberVerification.objects.get(member_no="wdl00001")
        self.assertEqual(record.status, "pending")
        self.assertIn("wdl00001", self.client.session.get("verify_nos", []))

    def test_mismatched_submit_rejected(self):
        shot = _png_file("xuexin.png")
        resp = self.client.post(reverse("member:verify"), {
            "name": "陌生人", "member_no": "wdl99999",
            "screenshot": shot, "website": "", "ts": "",
        })
        self.assertContains(resp, "不匹配")
        self.assertEqual(MemberVerification.objects.count(), 0)

    def test_approved_verify_page_backfills_wall_session(self):
        MemberVerification.objects.create(
            member_no=self.member.member_no, name=self.member.name,
            screenshot="", status=VERIFY_STATUS_APPROVED,
        )
        session = self.client.session
        session["verify_nos"] = [self.member.member_no]
        session.save()

        resp = self.client.get(reverse("member:verify"))
        self.assertEqual(resp.status_code, 200)
        wall = self.client.session.get("gallery_verified")
        self.assertEqual(wall["member_no"], self.member.member_no)
        self.assertEqual(wall["name"], self.member.name)

    def test_wall_restores_identity_from_approved_session_no(self):
        MemberVerification.objects.create(
            member_no=self.member.member_no, name=self.member.name,
            screenshot="", status=VERIFY_STATUS_APPROVED,
        )
        session = self.client.session
        session["verify_nos"] = [self.member.member_no]
        session.save()
        # 仅带提交过的编号、墙友会话身份丢失：交流墙凭已认证台账兜底恢复
        resp = self.client.get(reverse("gallery:wall_new"))
        self.assertIsNotNone(resp.context["form"])

    def test_approved_user_post_restores_identity_without_resubmit(self):
        record = MemberVerification.objects.create(
            member_no=self.member.member_no, name=self.member.name,
            screenshot="verify/old.png", status=VERIFY_STATUS_APPROVED,
        )
        # 模拟会话彻底丢失：不带任何会话编号与墙友身份
        self.client.session.flush()

        resp = self.client.post(reverse("member:verify"), {
            "name": "测试同学", "member_no": self.member.member_no,
            "website": "", "ts": "",
        })
        # 不要求重传截图，直接回到认证页并恢复墙友身份
        self.assertRedirects(resp, reverse("member:verify"))
        wall = self.client.session.get("gallery_verified")
        self.assertEqual(wall["member_no"], self.member.member_no)
        self.assertEqual(wall["name"], self.member.name)
        self.assertIn(self.member.member_no, self.client.session.get("verify_nos", []))

        # 审核记录仍是已认证：未改回待审核、未覆盖原截图、未新增记录
        record.refresh_from_db()
        self.assertEqual(record.status, VERIFY_STATUS_APPROVED)
        self.assertEqual(record.screenshot.name, "verify/old.png")
        self.assertEqual(MemberVerification.objects.count(), 1)

        # 恢复后可进入发帖页（身份已承认）
        wall_new = self.client.get(reverse("gallery:wall_new"))
        self.assertIsNotNone(wall_new.context["form"])

    def test_approved_wrong_name_does_not_restore(self):
        MemberVerification.objects.create(
            member_no=self.member.member_no, name=self.member.name,
            screenshot="verify/old.png", status=VERIFY_STATUS_APPROVED,
        )
        self.client.session.flush()
        resp = self.client.post(reverse("member:verify"), {
            "name": "姓名不符", "member_no": self.member.member_no,
            "screenshot": _png_file(), "website": "", "ts": "",
        })
        self.assertIsNone(self.client.session.get("gallery_verified"))
        record = MemberVerification.objects.get(member_no=self.member.member_no)
        self.assertEqual(record.status, VERIFY_STATUS_APPROVED)

    def test_pending_submit_without_screenshot_rejected(self):
        resp = self.client.post(reverse("member:verify"), {
            "name": "测试同学", "member_no": self.member.member_no,
            "website": "", "ts": "",
        })
        self.assertContains(resp, "学信网截图")
        self.assertEqual(MemberVerification.objects.count(), 0)


class WallFormTests(TestCase):
    def setUp(self):
        self.member = {"member_no": "wdl00001", "name": "测试同学",
                       "school": "测试大学", "major_grade": "本科2025级", "town": "武隆"}

    def test_body_rejects_html_tags(self):
        from apps.gallery.forms import WallPostForm
        form = WallPostForm(self.member, data={
            "title": "标题", "section": "bubble",
            "body": "<b>加粗</b>的留言", "website": "", "ts": "",
        })
        self.assertFalse(form.is_valid())
        self.assertIn("body", form.errors)

    def test_image_and_video_mutually_exclusive(self):
        from apps.gallery.forms import WallPostForm
        image = _png_file("a.jpg")
        video = SimpleUploadedFile("b.mp4", b"x", content_type="video/mp4")
        form = WallPostForm(self.member, data={
            "title": "标题", "section": "life", "body": "图文视频同时传",
            "website": "", "ts": "",
        }, files={"image": image, "video": video})
        self.assertFalse(form.is_valid())
        self.assertIn("video", form.errors)

    def test_title_and_body_both_blank_rejected(self):
        from apps.gallery.forms import WallPostForm
        form = WallPostForm(self.member, data={
            "title": "   ", "section": "bubble", "body": "  \n ",
            "website": "", "ts": "",
        })
        self.assertFalse(form.is_valid())
        self.assertTrue(form.non_field_errors())

    def test_title_only_allowed(self):
        from apps.gallery.forms import WallPostForm
        form = WallPostForm(self.member, data={
            "title": "只有标题", "section": "bubble", "body": "",
            "website": "", "ts": "",
        })
        self.assertTrue(form.is_valid(), form.errors)

    def test_body_only_allowed(self):
        from apps.gallery.forms import WallPostForm
        form = WallPostForm(self.member, data={
            "title": "", "section": "bubble", "body": "只有正文一段",
            "website": "", "ts": "",
        })
        self.assertTrue(form.is_valid(), form.errors)

    def test_display_title_fallback(self):
        only_body = WallPost(
            title="  ", section="bubble", body="第一段正文\n第二段",
            member_no="wdl00001", name="测试同学",
        )
        self.assertEqual(only_body.display_title, "第一段正文")
        empty = WallPost(
            title="", section="bubble", body="",
            member_no="wdl00001", name="测试同学",
        )
        self.assertEqual(empty.display_title, "交流帖")
