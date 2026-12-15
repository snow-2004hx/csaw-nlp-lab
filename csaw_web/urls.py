"""
URL configuration for csaw_web project.

全局路由总入口：把各个业务 App 的子路由汇总到这里。
"""

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.contrib.sitemaps import views as sitemap_views
from django.urls import include, path

from . import views
from .sitemaps import (
    ActivitySitemap,
    DepartmentSitemap,
    EventSitemap,
    NewsSitemap,
    StaticViewSitemap,
)

sitemaps = {
    "static": StaticViewSitemap,
    "news": NewsSitemap,
    "activity": ActivitySitemap,
    "event": EventSitemap,
    "department": DepartmentSitemap,
}

# 后台站点标题：左上角横幅与浏览器标签页均显示「管理端」品牌名
admin.site.site_header = "武隆大学生联谊会服务平台管理端"
admin.site.site_title = "武隆大学生联谊会服务平台管理端"

urlpatterns = [
    path("admin/", admin.site.urls),
    # 全站页面
    path("", views.home, name="home"),
    path("about/", views.about, name="about"),
    path("search/", views.search, name="search"),
    # 各业务模块子路由
    path("member/", include("apps.member.urls")),
    path("suggest/", include("apps.governance.urls")),
    path("news/", include("apps.news.urls")),
    path("activity/", include("apps.activity.urls")),
    path("events/", include("apps.events.urls")),
    path("organization/", include("apps.organization.urls")),
    path("gallery/", include("apps.gallery.urls")),
    # NLP 文本实验室（分词 / 语义检索 / 摘要生成）
    path("nlp/", include("apps.nlp.urls")),
    # 搜索引擎收录
    path("sitemap.xml", sitemap_views.sitemap, {"sitemaps": sitemaps}, name="sitemap"),
    path("robots.txt", views.robots_txt, name="robots"),
    # 健康检查（不写日志噪音，只供脚本与监控使用）
    path("healthz/", views.healthz, name="healthz"),
]

# 品牌化的错误页
handler403 = "csaw_web.views.permission_denied"
handler404 = "csaw_web.views.page_not_found"
handler500 = "csaw_web.views.server_error"

# 本地开发时，让 Django 能访问 media 下上传的文件
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
