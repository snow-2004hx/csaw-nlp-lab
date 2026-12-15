"""语料库构建：把已发布的业务数据整理成可检索的文档集合。

数据来源全部是站点自己的数据库表（资讯、活动、部门、交流墙），
索引在内存里按「数据指纹」缓存，后台新增或修改内容后自动重建，
避免每次请求都重新分词。
"""

import threading
import time

from django.db import DatabaseError
from django.db.models import Max

from apps.activity.models import Activity
from apps.gallery.models import WallPost
from apps.news.models import NewsArticle
from apps.organization.models import Department

from .retrieval import TfidfIndex

_lock = threading.Lock()
_cache = {"fingerprint": None, "index": None, "checked_at": 0.0}

# 数据指纹的有效期：5 秒内不再重复查四张表的 max(id)/max(时间)，
# 高频访问（搜索、实验台、资讯详情并发打开）时省下每请求 4 条聚合查询。
FINGERPRINT_TTL = 5.0


def _fingerprint():
    """用各表的最大 id 与最新更新时间组合出数据指纹。"""
    parts = []
    for model, field in (
        (NewsArticle, "published_at"),
        (Activity, "created_at"),
        (WallPost, "created_at"),
        (Department, "id"),
    ):
        try:
            agg = model.objects.aggregate(latest=Max(field), latest_id=Max("id"))
            parts.append((agg.get("latest_id") or 0, str(agg.get("latest") or "")))
        except DatabaseError:  # 表结构缺失时不影响其它栏目
            parts.append((0, ""))
    return tuple(parts)


def build_documents():
    """按栏目读取已发布内容，统一成 {kind, id, title, summary, content, url, meta}。"""
    documents = []

    for item in NewsArticle.objects.filter(is_published=True).only(
        "id", "title", "summary", "content", "published_at", "is_pinned"
    ):
        documents.append({
            "kind": "news",
            "kind_label": "资讯要闻",
            "prior": 1.0,
            "id": item.pk,
            "title": item.title,
            "summary": item.summary,
            "content": item.content,
            "url": item.get_absolute_url(),
            "meta": item.published_at.strftime("%Y-%m-%d"),
        })

    for item in Activity.objects.filter(is_published=True).only(
        "id", "title", "summary", "content", "start_date", "location"
    ):
        documents.append({
            "kind": "activity",
            "kind_label": "活动掠影",
            "prior": 1.0,
            "id": item.pk,
            "title": item.title,
            "summary": item.summary,
            "content": item.content,
            "url": item.get_absolute_url(),
            "meta": f"{item.start_date:%Y-%m-%d} {item.location}".strip(),
        })

    for item in WallPost.objects.filter(is_hidden=False).only(
        "id", "title", "body", "created_at"
    ):
        documents.append({
            "kind": "wall",
            "kind_label": "乡愁",
            "prior": 0.95,
            "id": item.pk,
            "title": item.title,
            "summary": "",
            "content": item.body or "",
            "url": f"/gallery/{item.pk}/",
            "meta": item.created_at.strftime("%Y-%m-%d"),
        })

    for item in Department.objects.only("id", "name", "brief", "intro", "duties", "slug", "center"):
        documents.append({
            "kind": "dept",
            "kind_label": "组织架构",
            "prior": 0.8,
            "id": item.pk,
            "title": item.name,
            "summary": item.brief or "",
            "content": f"{item.intro or ''} {item.duties or ''}",
            "url": f"/organization/{item.slug}/",
            "meta": item.get_center_display(),
        })

    return documents


def get_index():
    """取全局索引；数据有变化时重建（线程内加锁，避免并发重复构建）。

    指纹在 FINGERPRINT_TTL 内直接复用，因此稳态下每个请求不再查库；
    后台改完内容最多 5 秒后自动生效，兼顾「改完就能搜到」与「不重复查询」。
    """
    now = time.monotonic()
    cached = _cache["index"]
    if cached is not None and now - _cache["checked_at"] < FINGERPRINT_TTL:
        return cached

    fingerprint = _fingerprint()
    with _lock:
        if _cache["index"] is not None and _cache["fingerprint"] == fingerprint:
            _cache["checked_at"] = now
            return _cache["index"]
        index = TfidfIndex(build_documents()).build()
        _cache["fingerprint"] = fingerprint
        _cache["index"] = index
        _cache["checked_at"] = now
        return index


def corpus_stats(index=None):
    """语料规模统计，展示在实验台顶部；可传入已取到的索引，避免重复构建。"""
    index = index or get_index()
    total = len(index.documents)
    terms = len(index.idf)
    by_kind = {}
    for doc in index.documents:
        by_kind[doc["kind_label"]] = by_kind.get(doc["kind_label"], 0) + 1
    return {"documents": total, "terms": terms, "by_kind": by_kind}

