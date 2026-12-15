"""共治建议：编号生成、提交校验、进度查询与页面渲染。"""

import re
from datetime import date

from django.core import signing
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.governance.forms import TS_SALT
from apps.governance.models import Suggestion, add_workdays, normalize_number

NUMBER_RE = re.compile(r"^WDL\d{8}-\d{4}$")


class NumberTests(TestCase):
    def test_number_format(self):
        s = Suggestion.objects.create(category="activity", content="希望寒假多办几场返乡实践活动")
        self.assertRegex(s.number, NUMBER_RE)
        self.assertEqual(s.number_key, s.number.replace("-", ""))
        self.assertTrue(s.number_key.startswith("WDL"))
        self.assertEqual(len(s.number.split("-")[1]), 4)

    def test_numbers_are_unique(self):
        numbers = {
            Suggestion.objects.create(category="other", content="这是第 %d 条测试建议内容" % i).number
            for i in range(20)
        }
        self.assertEqual(len(numbers), 20)

    def test_normalize_number_is_lenient(self):
        self.assertEqual(normalize_number("wdl-20261206-4821"), "WDL202612064821")
        self.assertEqual(normalize_number(" WDL 20261206 4821 "), "WDL202612064821")

    def test_workdays_skip_weekend(self):
        friday = date(2026, 12, 4)
        self.assertEqual(add_workdays(friday), date(2026, 12, 9))  # 周五 + 3 个工作日 = 下周三
        monday = date(2026, 12, 7)
        self.assertEqual(add_workdays(monday), date(2026, 12, 10))

    def test_due_on_set_on_create(self):
        s = Suggestion.objects.create(category="growth", content="希望开办公文写作培训课程")
        self.assertIsNotNone(s.due_on)
        self.assertGreater(s.due_on, timezone.localdate())


class SuggestionPageTests(TestCase):
    def test_index_shows_six_categories(self):
        resp = self.client.get(reverse("governance:index"))
        self.assertEqual(resp.status_code, 200)
        html = resp.content.decode()
        for label in ("活动建议", "组织运行", "资源对接", "成员相处", "个人发展", "其他"):
            self.assertIn(label, html)
        self.assertIn("查询建议进度", html)
        self.assertIn("去提意见", html)

    def test_create_from_card_locks_category(self):
        """从方向卡片进入时方向已锁定，页面上不再出现方向选择器。"""
        resp = self.client.get(reverse("governance:create"), {"c": "resource"})
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "suggest-fixed")
        self.assertContains(resp, "资源对接")
        self.assertContains(resp, 'name="c" value="resource"')
        self.assertNotContains(resp, 'type="radio" name="category"')

    def test_create_without_category_keeps_selector(self):
        resp = self.client.get(reverse("governance:create"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'type="radio" name="category"')
        self.assertNotContains(resp, "suggest-fixed")

    def test_locked_category_overrides_posted_value(self):
        resp = self.client.post(
            reverse("governance:create") + "?c=other",
            self.payload(category="activity"),
        )
        self.assertRedirects(resp, reverse("governance:success"))
        self.assertEqual(Suggestion.objects.get().category, "other")

    def test_create_page_ignores_unknown_category(self):
        resp = self.client.get(reverse("governance:create"), {"c": "not-a-cat"})
        self.assertEqual(resp.status_code, 200)
        self.assertNotContains(resp, "not-a-cat")

    def payload(self, **overrides):
        data = {
            "category": "activity",
            "content": "建议寒假多做几场返乡实践，安排在两三个镇街轮流办。",
            "contact": "",
            "ts": signing.dumps(timezone.now().timestamp() - 10, salt=TS_SALT),
        }
        data.update(overrides)
        return data

    def test_submit_creates_and_redirects(self):
        resp = self.client.post(reverse("governance:create"), self.payload())
        self.assertRedirects(resp, reverse("governance:success"))
        self.assertEqual(Suggestion.objects.count(), 1)
        s = Suggestion.objects.first()
        self.assertEqual(s.category, "activity")
        self.assertEqual(s.status, "pending")

        done = self.client.get(reverse("governance:success"))
        self.assertContains(done, s.number)
        self.assertContains(done, "请记下建议编号")

    def test_success_without_session_redirects_to_index(self):
        resp = self.client.get(reverse("governance:success"))
        self.assertRedirects(resp, reverse("governance:index"))

    def test_short_content_rejected(self):
        resp = self.client.post(reverse("governance:create"), self.payload(content="太短了"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "至少 10 个字")
        self.assertEqual(Suggestion.objects.count(), 0)

    def test_missing_category_rejected(self):
        resp = self.client.post(reverse("governance:create"), self.payload(category=""))
        self.assertContains(resp, "请选择一个建议方向")
        self.assertEqual(Suggestion.objects.count(), 0)

    def test_too_fast_rejected(self):
        resp = self.client.post(
            reverse("governance:create"),
            self.payload(ts=signing.dumps(timezone.now().timestamp(), salt=TS_SALT)),
        )
        self.assertContains(resp, "提交太快")
        self.assertEqual(Suggestion.objects.count(), 0)

    def test_honeypot_silently_dropped(self):
        resp = self.client.post(
            reverse("governance:create"),
            self.payload(website="https://spam.example"),
        )
        self.assertRedirects(
            resp, reverse("governance:success"), fetch_redirect_response=False
        )
        self.assertEqual(Suggestion.objects.count(), 0)

    def test_contact_phone_validated(self):
        resp = self.client.post(reverse("governance:create"), self.payload(contact="1234"))
        self.assertContains(resp, "手机号格式不正确")
        resp = self.client.post(reverse("governance:create"), self.payload(contact="wx_hxf2026"))
        self.assertRedirects(resp, reverse("governance:success"))


class TrackTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.s = Suggestion.objects.create(
            category="operation", content="报名表格式反复变动，希望固定一个模板。"
        )

    def test_track_exact_number(self):
        resp = self.client.get(reverse("governance:index"), {"no": self.s.number})
        self.assertContains(resp, self.s.number)
        self.assertContains(resp, "报名表格式")
        self.assertContains(resp, "待受理")

    def test_track_without_hyphen_and_lowercase(self):
        resp = self.client.get(
            reverse("governance:index"), {"no": self.s.number.replace("-", "").lower()}
        )
        self.assertContains(resp, "报名表格式")

    def test_track_not_found(self):
        resp = self.client.get(reverse("governance:index"), {"no": "WDL20261206-0000"})
        self.assertContains(resp, "没有查到编号")

    def test_track_shows_reply(self):
        self.s.reply = "已统一模板，下周起在共享盘发布。"
        self.s.status = "replied"
        self.s.replied_at = timezone.now()
        self.s.save()
        resp = self.client.get(reverse("governance:index"), {"no": self.s.number})
        self.assertContains(resp, "组织部反馈")
        self.assertContains(resp, "已统一模板")
        self.assertContains(resp, "已答复")