"""青年活动报名：身份核验、防重复报名与志愿服务部权限隔离。"""

from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.events.models import Enrollment, Event
from apps.member.models import MemberRegistration


class SignupTests(TestCase):
    def setUp(self):
        self.active = MemberRegistration.objects.create(
            name="测试同学", member_no="wdl00001", phone="13800000001",
            school="测试大学", status="active", gender="male", town="武隆",
            graduation_year=2028, political="league", join_return="yes",
        )
        self.graduated = MemberRegistration.objects.create(
            name="毕业学长", member_no="wdl00002", phone="13800000002",
            school="示例学院", status="graduated", gender="female", town="白马",
            graduation_year=2024, political="league", join_return="no",
        )
        now = timezone.now()
        self.event = Event.objects.create(
            title="测试志愿活动", category="volunteer", department="志愿服务部",
            location="武隆", quota=20, points=2,
            signup_start=now - timezone.timedelta(hours=1),
            signup_end=now + timezone.timedelta(days=3),
            start_at=now + timezone.timedelta(days=5),
            end_at=now + timezone.timedelta(days=5, hours=2),
        )
        self.url = reverse("events:detail", args=[self.event.pk])

    def post(self, **data):
        payload = {"name": "", "member_no": "", "phone": "13800000001", "note": ""}
        payload.update(data)
        return self.client.post(self.url, payload)

    def test_valid_signup_succeeds(self):
        resp = self.post(name="测试同学", member_no="wdl00001")
        self.assertRedirects(resp, reverse("events:success"))
        self.assertEqual(Enrollment.objects.count(), 1)
        enrollment = Enrollment.objects.first()
        self.assertEqual(enrollment.member_no, "wdl00001")
        self.assertEqual(enrollment.name, "测试同学")

    def test_name_number_mismatch_rejected(self):
        resp = self.post(name="陌生人", member_no="wdl00001")
        self.assertContains(resp, "姓名与会员编号不匹配")
        self.assertEqual(Enrollment.objects.count(), 0)

    def test_inactive_status_rejected(self):
        resp = self.post(name="毕业学长", member_no="wdl00002")
        self.assertContains(resp, "会籍状态不可报名")
        self.assertEqual(Enrollment.objects.count(), 0)

    def test_unknown_number_rejected(self):
        resp = self.post(name="张三", member_no="wdl99999")
        self.assertContains(resp, "姓名与会员编号不匹配")
        self.assertEqual(Enrollment.objects.count(), 0)

    def test_duplicate_signup_blocked(self):
        self.post(name="测试同学", member_no="wdl00001")
        resp = self.post(name="测试同学", member_no="wdl00001")
        self.assertContains(resp, "重复提交")
        self.assertEqual(Enrollment.objects.count(), 1)

    def test_phone_required(self):
        resp = self.post(name="测试同学", member_no="wdl00001", phone="")
        self.assertFalse(resp.context["form"].is_valid())
        self.assertEqual(Enrollment.objects.count(), 0)


class VolunteerAdminPermissionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("setup_sub_admins", verbosity=0)

    def test_zyfwb_only_sees_events(self):
        from django.contrib.auth import get_user_model

        user = get_user_model().objects.get(username="ZYFWB")
        self.assertTrue(user.is_staff)
        self.assertFalse(user.is_superuser)
        self.assertTrue(user.has_perm("events.view_event"))
        self.assertTrue(user.has_perm("events.add_event"))
        self.assertTrue(user.has_perm("events.view_enrollment"))
        self.assertFalse(user.has_perm("events.add_enrollment"))
        self.assertFalse(user.has_perm("member.view_memberregistration"))
        self.assertFalse(user.has_perm("news.view_newsarticle"))

        self.client.force_login(user)
        self.assertEqual(self.client.get("/admin/events/event/").status_code, 200)
        self.assertEqual(self.client.get("/admin/events/enrollment/").status_code, 200)
        self.assertEqual(
            self.client.get("/admin/member/memberregistration/").status_code, 403
        )
        self.assertEqual(self.client.get("/admin/news/newsarticle/").status_code, 403)
