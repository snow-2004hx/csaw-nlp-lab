"""全站冒烟测试：主要页面、搜索、会员登记与 SEO 入口。

运行： python manage.py test tests
"""

from django.core import signing
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.activity.models import Activity
from apps.events.models import Event
from apps.member.forms import TS_SALT
from apps.member.models import MemberRegistration
from apps.news.models import NewsArticle
from apps.organization.models import Department


class PageSmokeTests(TestCase):
    """公开页面都应正常打开，且不出现模板变量未解析的痕迹。"""

    @classmethod
    def setUpTestData(cls):
        cls.news = NewsArticle.objects.create(
            title="返乡实践招募公告", summary="面向武隆籍在校大学生", content="报名从速。"
        )
        cls.activity = Activity.objects.create(
            title="志愿服务进社区", location="芙蓉街道", summary="环境整治"
        )
        cls.dept, _ = Department.objects.get_or_create(
            slug="test-dept", defaults={"name": "测试部门", "brief": "测试", "is_active": True}
        )
        cls.event = Event.objects.create(
            title="测试志愿活动", category="volunteer", department="志愿服务部",
            location="武隆", quota=20, points=2,
            signup_start=timezone.now() - timezone.timedelta(hours=1),
            signup_end=timezone.now() + timezone.timedelta(days=3),
            start_at=timezone.now() + timezone.timedelta(days=5),
            end_at=timezone.now() + timezone.timedelta(days=5, hours=2),
        )

    def test_public_pages(self):
        urls = [
            reverse("home"), reverse("about"), reverse("news:list"),
            reverse("activity:list"), reverse("events:list"), reverse("events:success"),
            reverse("gallery:index"),
            reverse("organization:index"), reverse("member:register"),
            reverse("member:success"), reverse("member:points"),
            reverse("governance:index"), reverse("governance:create"),
            reverse("search"),
        ]
        for url in urls:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_detail_pages(self):
        for url in [
            reverse("news:detail", args=[self.news.pk]),
            reverse("activity:detail", args=[self.activity.pk]),
            reverse("events:detail", args=[self.event.pk]),
        ]:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_old_gallery_detail_is_offline(self):
        """旧乡愁影像详情已前台下线，直连返回 404；数据保留在库。"""
        from apps.gallery.models import SceneryPhoto

        photo = SceneryPhoto.objects.create(
            title="已下线影像", category="voice", image="gallery/scenery/demo.jpg",
        )
        resp = self.client.get(reverse("gallery:detail", args=[photo.pk]))
        self.assertEqual(resp.status_code, 404)

    def test_search_groups(self):
        resp = self.client.get(reverse("search"), {"q": "返乡"})
        # 命中词会被 <mark> 包裹，逐字判断标题其余部分仍在
        self.assertContains(resp, "实践招募公告")
        self.assertContains(resp, "<mark>返乡</mark>", html=False)
        self.assertContains(resp, "共")

    def test_seo_endpoints(self):
        robots = self.client.get(reverse("robots")).content.decode()
        self.assertIn("Sitemap:", robots)
        self.assertIn("Disallow: /admin/", robots)
        sitemap = self.client.get("/sitemap.xml")
        self.assertEqual(sitemap.status_code, 200)
        self.assertIn("/gallery/", sitemap.content.decode())

    def test_404_page(self):
        resp = self.client.get("/this-page-does-not-exist/")
        self.assertEqual(resp.status_code, 404)

    def test_403_page(self):
        from csaw_web import views

        resp = views.permission_denied(None, None)
        self.assertEqual(resp.status_code, 403)
        self.assertIn("403", resp.content.decode())

    def test_healthz(self):
        resp = self.client.get(reverse("healthz"))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["status"], "ok")

    def test_search_highlight(self):
        resp = self.client.get(reverse("search"), {"q": "返乡"})
        self.assertContains(resp, "<mark>返乡</mark>", html=False)

    def test_news_prev_next(self):
        older = NewsArticle.objects.create(
            title="上个月的志愿活动", content="旧闻",
            published_at=timezone.now() - timezone.timedelta(days=10),
        )
        newer = NewsArticle.objects.create(
            title="最新的招新通知", content="新闻",
            published_at=timezone.now() + timezone.timedelta(days=1),
        )
        resp = self.client.get(reverse("news:detail", args=[self.news.pk]))
        self.assertEqual(resp.context["prev_article"].pk, older.pk)
        self.assertEqual(resp.context["next_article"].pk, newer.pk)
        self.assertContains(resp, "上一篇")
        self.assertContains(resp, "下一篇")

    def test_activity_prev_next(self):
        older = Activity.objects.create(
            title="去年的敬老活动", start_date=timezone.localdate() - timezone.timedelta(days=30)
        )
        newer = Activity.objects.create(
            title="下周的支教活动", start_date=timezone.localdate() + timezone.timedelta(days=7)
        )
        resp = self.client.get(reverse("activity:detail", args=[self.activity.pk]))
        self.assertEqual(resp.context["prev_activity"].pk, older.pk)
        self.assertEqual(resp.context["next_activity"].pk, newer.pk)

    def test_home_keeps_fixed_slots(self):
        """首页只留 4 条动态、2 个活动，多出来的靠“更多”进入列表页。"""
        for i in range(3):
            NewsArticle.objects.create(title=f"第{i + 2}条追加动态", content="填充")
        for i in range(2):
            Activity.objects.create(title=f"第{i + 2}个追加活动", start_date=timezone.localdate())

        resp = self.client.get(reverse("home"))
        self.assertEqual(len(resp.context["latest_news"]), 4)
        self.assertEqual(len(resp.context["latest_activities"]), 2)
        self.assertEqual(resp.content.decode().count('class="news-text"'), 4)
        self.assertEqual(resp.content.decode().count('class="home-act"'), 2)


class MemberFormTests(TestCase):
    """会员登记的校验与反垃圾逻辑。"""

    def payload(self, **overrides):
        data = {
            "name": "贺雪烽",
            "gender": "male",
            "town": "芙蓉街道",
            "phone": "13800000001",
            "school": "重庆工商职业学院",
            "major_grade": "物联网 本科2023级",
            "graduation_year": 2027,
            "political": "party",
            "specialty": "",
            "join_return": "yes",
        }
        data.update(overrides)
        return data

    def valid_ts(self):
        return signing.dumps(timezone.now().timestamp() - 10, salt=TS_SALT)

    def test_register_ok(self):
        resp = self.client.post(
            reverse("member:register"), self.payload(ts=self.valid_ts())
        )
        self.assertRedirects(resp, reverse("member:success"))
        self.assertEqual(MemberRegistration.objects.count(), 1)

    def test_duplicate_phone(self):
        MemberRegistration.objects.create(**{
            k: v for k, v in self.payload().items() if k != "ts"
        })
        resp = self.client.post(
            reverse("member:register"), self.payload(ts=self.valid_ts())
        )
        self.assertContains(resp, "已提交过")
        self.assertEqual(MemberRegistration.objects.count(), 1)

    def test_duplicate_profile_fields(self):
        # 手机号不同，但姓名、镇街、学校、专业年级四项一致，仍判为重复登记
        MemberRegistration.objects.create(**{
            k: v for k, v in self.payload().items() if k != "ts"
        })
        resp = self.client.post(
            reverse("member:register"),
            self.payload(phone="13800000002", ts=self.valid_ts()),
        )
        self.assertContains(resp, "已登记过")
        self.assertEqual(MemberRegistration.objects.count(), 1)

    def test_honeypot_silently_dropped(self):
        resp = self.client.post(
            reverse("member:register"),
            self.payload(website="https://spam.example", ts=self.valid_ts()),
        )
        self.assertRedirects(resp, reverse("member:success"))
        self.assertEqual(MemberRegistration.objects.count(), 0)

    def test_too_fast_rejected(self):
        payload = self.payload(ts=signing.dumps(timezone.now().timestamp(), salt=TS_SALT))
        resp = self.client.post(reverse("member:register"), payload)
        self.assertContains(resp, "提交太快")
        self.assertEqual(MemberRegistration.objects.count(), 0)
