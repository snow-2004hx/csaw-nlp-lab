"""二级管理员权限边界测试：宣传部 / 组织部两个账号只能进各自板块。"""

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management import call_command
from django.test import TestCase

User = get_user_model()

XCB_GROUP = "宣传部管理员"
ZZB_GROUP = "组织部管理员"


class SubAdminPermissionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("setup_sub_admins", verbosity=0)

    def login(self, username):
        self.client.force_login(User.objects.get(username=username))

    # ---------- 账号与组 ----------
    def test_accounts_are_staff_not_superuser(self):
        for username, group in (("XCB", XCB_GROUP), ("ZZB", ZZB_GROUP)):
            user = User.objects.get(username=username)
            self.assertTrue(user.is_staff)
            self.assertFalse(user.is_superuser)
            self.assertEqual([g.name for g in user.groups.all()], [group])

    def test_command_is_idempotent(self):
        call_command("setup_sub_admins", verbosity=0)
        self.assertEqual(Group.objects.filter(name=XCB_GROUP).count(), 1)
        self.assertEqual(Group.objects.filter(name=ZZB_GROUP).count(), 1)
        self.assertEqual(User.objects.filter(username="XCB").count(), 1)
        self.assertEqual(User.objects.filter(username="ZZB").count(), 1)

    def test_default_passwords(self):
        from django.contrib.auth import authenticate

        self.assertIsNotNone(authenticate(username="XCB", password="Csaw@Demo26"))
        self.assertIsNotNone(authenticate(username="ZZB", password="Csaw@Demo26"))

    def test_legacy_lowercase_account_is_renamed(self):
        """早期小写账号会被改名接手，不会出现两个同名账号。"""
        User.objects.filter(username="XCB").delete()
        User.objects.create(username="xcb", password="x", is_staff=True)
        call_command("setup_sub_admins", verbosity=0)
        self.assertTrue(User.objects.filter(username="XCB").exists())
        self.assertFalse(User.objects.filter(username="xcb").exists())
        self.assertEqual(
            [g.name for g in User.objects.get(username="XCB").groups.all()], [XCB_GROUP]
        )

    def test_superuser_untouched(self):
        """命令不会把超级管理员降级或塞进二级组。"""
        su = User.objects.create_superuser("HXF_TEST", password="x")
        call_command("setup_sub_admins", verbosity=0)
        su.refresh_from_db()
        self.assertTrue(su.is_superuser)
        self.assertEqual(su.groups.count(), 0)

    def test_delete_permission_kept_for_supervisor_only(self):
        """组织部账号无删除会员数据的权限，删除仍归超级管理员。"""
        zzb = User.objects.get(username="ZZB")
        self.assertTrue(zzb.has_perm("member.view_memberregistration"))
        self.assertFalse(zzb.has_perm("member.delete_memberregistration"))
        xcb = User.objects.get(username="XCB")
        self.assertTrue(xcb.has_perm("news.delete_newsarticle"))
        self.assertFalse(xcb.has_perm("member.view_memberregistration"))
        # 宣传部对接交流墙：可查看 / 隐藏 / 删除墙帖与跟帖，不手工新增
        self.assertTrue(xcb.has_perm("gallery.view_wallpost"))
        self.assertTrue(xcb.has_perm("gallery.change_wallpost"))
        self.assertTrue(xcb.has_perm("gallery.delete_wallpost"))
        self.assertTrue(xcb.has_perm("gallery.view_wallcomment"))
        self.assertFalse(xcb.has_perm("gallery.add_wallpost"))
        # 旧乡愁影像后台入口已收回，宣传部不再持有其权限
        self.assertFalse(xcb.has_perm("gallery.view_sceneryphoto"))
        self.assertFalse(xcb.has_perm("gallery.view_gallerycomment"))
        # 墙友认证归组织部核验：可查看 / 改状态，不新增 / 删除；宣传部不可见
        self.assertTrue(zzb.has_perm("member.view_memberverification"))
        self.assertTrue(zzb.has_perm("member.change_memberverification"))
        self.assertFalse(zzb.has_perm("member.add_memberverification"))
        self.assertFalse(zzb.has_perm("member.delete_memberverification"))
        self.assertFalse(xcb.has_perm("member.view_memberverification"))

    # ---------- 工作台 ----------
    def test_xcb_dashboard_only_content_section(self):
        self.login("XCB")
        html = self.client.get("/admin/").content.decode()
        self.assertIn("内容发布", html)
        self.assertNotIn("会员与积分", html)
        self.assertNotIn("组织架构", html)
        self.assertNotIn("系统与权限", html)

    def test_zzb_dashboard_only_member_section(self):
        self.login("ZZB")
        html = self.client.get("/admin/").content.decode()
        self.assertIn("会员与积分", html)
        self.assertNotIn("内容发布", html)
        self.assertNotIn("组织架构", html)
        self.assertNotIn("系统与权限", html)

    # ---------- 越权直连 ----------
    def test_xcb_blocked_from_member_admin(self):
        self.login("XCB")
        self.assertEqual(self.client.get("/admin/member/pointsrecord/").status_code, 403)
        self.assertEqual(self.client.get("/admin/member/memberregistration/").status_code, 403)
        self.assertEqual(self.client.get("/admin/member/memberverification/").status_code, 403)
        self.assertEqual(self.client.get("/admin/organization/officer/").status_code, 403)
        self.assertEqual(self.client.get("/admin/auth/user/").status_code, 403)

    def test_zzb_blocked_from_content_admin(self):
        self.login("ZZB")
        self.assertEqual(self.client.get("/admin/news/newsarticle/").status_code, 403)
        self.assertEqual(self.client.get("/admin/activity/activity/").status_code, 403)
        self.assertEqual(self.client.get("/admin/gallery/wallpost/").status_code, 403)
        self.assertEqual(self.client.get("/admin/gallery/wallcomment/").status_code, 403)
        self.assertEqual(self.client.get("/admin/auth/user/").status_code, 403)

    def test_own_sections_open(self):
        self.login("XCB")
        for url in ("/admin/news/newsarticle/", "/admin/activity/activity/",
                    "/admin/gallery/wallpost/", "/admin/gallery/wallcomment/"):
            self.assertEqual(self.client.get(url).status_code, 200, url)
        self.client.logout()
        self.login("ZZB")
        for url in ("/admin/member/pointsrecord/", "/admin/member/memberregistration/",
                    "/admin/member/memberverification/"):
            self.assertEqual(self.client.get(url).status_code, 200, url)

    # ---------- 共治建议 ----------
    def test_zzb_handles_suggestions(self):
        """建议归组织部：能看列表、能改状态与答复，但没有新增和删除权限。"""
        zzb = User.objects.get(username="ZZB")
        self.assertTrue(zzb.has_perm("governance.view_suggestion"))
        self.assertTrue(zzb.has_perm("governance.change_suggestion"))
        self.assertFalse(zzb.has_perm("governance.add_suggestion"))
        self.assertFalse(zzb.has_perm("governance.delete_suggestion"))

        self.login("ZZB")
        self.assertEqual(self.client.get("/admin/governance/suggestion/").status_code, 200)
        self.assertEqual(self.client.get("/admin/governance/suggestion/add/").status_code, 403)

    def test_xcb_blocked_from_suggestions(self):
        xcb = User.objects.get(username="XCB")
        self.assertFalse(xcb.has_perm("governance.view_suggestion"))
        self.login("XCB")
        self.assertEqual(self.client.get("/admin/governance/suggestion/").status_code, 403)
