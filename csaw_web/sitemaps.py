from django.contrib.sitemaps import Sitemap
from django.urls import reverse

from apps.activity.models import Activity
from apps.events.models import Event
from apps.news.models import NewsArticle
from apps.organization.models import Department


class StaticViewSitemap(Sitemap):
    """站点主要入口页。"""

    priority = 0.8
    changefreq = "weekly"

    def items(self):
        return [
            "home",
            "about",
            "news:list",
            "activity:list",
            "events:list",
            "gallery:index",
            "organization:index",
            "member:register",
        ]

    def location(self, item):
        return reverse(item)


class NewsSitemap(Sitemap):
    """已发布的资讯详情。"""

    changefreq = "monthly"
    priority = 0.6

    def items(self):
        return NewsArticle.objects.filter(is_published=True)

    def lastmod(self, obj):
        return obj.published_at


class ActivitySitemap(Sitemap):
    """已发布的活动详情。"""

    changefreq = "monthly"
    priority = 0.6

    def items(self):
        return Activity.objects.filter(is_published=True)

    def lastmod(self, obj):
        return obj.start_date

class EventSitemap(Sitemap):
    """已发布的青年活动详情。"""

    changefreq = "weekly"
    priority = 0.6

    def items(self):
        return Event.objects.filter(is_published=True)

    def lastmod(self, obj):
        return obj.created_at


class DepartmentSitemap(Sitemap):
    """部门专栏详情页。"""

    changefreq = "monthly"
    priority = 0.7

    def items(self):
        return Department.objects.filter(is_active=True)

    def location(self, obj):
        return reverse("organization:dept", args=[obj.slug])
