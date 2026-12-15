from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase

User = get_user_model()


class RenameSuperuserTests(TestCase):
    """超级管理员改名：密码与权限不变，可重复执行，不误伤普通账号。"""

    def test_rename_keeps_password_and_flags(self):
        user = User.objects.create_superuser("HXF", password="KeepMe123!")
        call_command("rename_superuser", old="HXF", new="WDL")

        renamed = User.objects.get(username="WDL")
        self.assertEqual(renamed.pk, user.pk)
        self.assertTrue(renamed.is_superuser)
        self.assertTrue(renamed.is_staff)
        self.assertTrue(renamed.check_password("KeepMe123!"))
        self.assertFalse(User.objects.filter(username="HXF").exists())

    def test_idempotent(self):
        User.objects.create_superuser("HXF", password="KeepMe123!")
        call_command("rename_superuser", old="HXF", new="WDL")
        call_command("rename_superuser", old="HXF", new="WDL")
        self.assertEqual(User.objects.filter(username="WDL").count(), 1)

    def test_refuses_ordinary_user(self):
        User.objects.create_user("HXF", password="KeepMe123!")
        call_command("rename_superuser", old="HXF", new="WDL", verbosity=0)
        self.assertTrue(User.objects.filter(username="HXF").exists())
        self.assertFalse(User.objects.filter(username="WDL").exists())

    def test_refuses_when_target_exists(self):
        User.objects.create_superuser("HXF", password="KeepMe123!")
        User.objects.create_user("WDL", password="Other123!")
        call_command("rename_superuser", old="HXF", new="WDL")
        self.assertTrue(User.objects.filter(username="HXF").exists())
