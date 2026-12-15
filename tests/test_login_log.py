"""登录日志测试：成功登录、失败尝试、退出登录三类信号均落库。"""

from django.contrib.auth import get_user_model
from django.test import TestCase

from apps.accounts.models import LoginLog

User = get_user_model()


class LoginLogTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="logtester",
            password="StrongPass-2026",
            is_staff=True,
        )

    def test_login_success_writes_log(self):
        ok = self.client.login(username="logtester", password="StrongPass-2026")
        self.assertTrue(ok)
        log = LoginLog.objects.get(action="login_success")
        self.assertEqual(log.user, self.user)
        self.assertEqual(log.username, "logtester")
        self.assertIsInstance(log.ip, str)

    def test_client_ip_prefers_forwarded_for(self):
        from apps.accounts.signals import _client_ip

        class Req:
            META = {"HTTP_X_FORWARDED_FOR": "203.0.113.7, 10.0.0.1", "REMOTE_ADDR": "10.0.0.1"}

        self.assertEqual(_client_ip(Req()), "203.0.113.7")

        class ReqNoProxy:
            META = {"REMOTE_ADDR": "198.51.100.2"}

        self.assertEqual(_client_ip(ReqNoProxy()), "198.51.100.2")
        self.assertEqual(_client_ip(None), "")

    def test_login_failed_writes_log_without_user(self):
        ok = self.client.login(username="logtester", password="wrong-password")
        self.assertFalse(ok)
        log = LoginLog.objects.get(action="login_failed")
        self.assertIsNone(log.user)
        self.assertEqual(log.username, "logtester")
        self.assertIn("错误", log.message)

    def test_logout_writes_log(self):
        self.client.login(username="logtester", password="StrongPass-2026")
        self.client.logout()
        log = LoginLog.objects.get(action="logout")
        self.assertEqual(log.user, self.user)
        self.assertEqual(log.username, "logtester")

    def test_dashboard_entry_visible_to_superuser(self):
        admin = User.objects.create_superuser(
            username="dashadmin", password="x12345678", email=""
        )
        self.client.force_login(admin)
        response = self.client.get("/admin/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "/admin/accounts/loginlog/")
        self.assertContains(response, "登录日志")

    def test_dashboard_entry_hidden_from_regular_staff(self):
        self.client.force_login(self.user)
        response = self.client.get("/admin/")
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "/admin/accounts/loginlog/")

    def test_admin_is_readonly(self):
        from apps.accounts.admin import LoginLogAdmin

        model_admin = LoginLogAdmin(LoginLog, None)
        self.assertFalse(model_admin.has_add_permission(None))
        self.assertFalse(model_admin.has_change_permission(None))
        self.assertFalse(model_admin.has_delete_permission(None))
