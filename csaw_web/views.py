"""全站公共视图：首页、关于学联、全站搜索、健康检查、robots 与错误页。"""

import re
from functools import lru_cache

from django.db import connection
from django.db.models import Q
from django.http import HttpResponse, JsonResponse
from django.shortcuts import render
from django.utils.html import escape
from django.utils.safestring import mark_safe

from apps.activity.models import Activity
from apps.gallery.models import WallPost
from apps.news.models import NewsArticle
from apps.organization.models import Department


def home(request):
    """首页：学联简介 + 最新动态 + 活动掠影 + 交流墙图文预览。"""
    latest_news = NewsArticle.objects.filter(is_published=True)[:4]
    latest_activities = Activity.objects.filter(is_published=True)[:2]
    # 首页底部网格只展示带图片或封面的说说；纯文字帖不进入首页预览
    latest_wall = (
        WallPost.objects.filter(is_hidden=False)
        .filter(Q(image__gt="") | Q(cover__gt=""))
        .order_by("-is_pinned", "-created_at")[:4]
    )
    return render(request, "index.html", {
        "latest_news": latest_news,
        "latest_activities": latest_activities,
        "latest_wall": latest_wall,
    })


def about(request):
    """关于学联：学联简介、职能、组织架构入口与联系方式。"""
    return render(request, "about.html")


@lru_cache(maxsize=256)
def _mark_pattern(keyword):
    """关键词高亮用的正则；同一关键词在列表里反复出现时不必重复编译。"""
    return re.compile(re.escape(escape(keyword)), re.IGNORECASE)


def _highlight(text, keyword):
    """把关键词包成 <mark>，先转义再拼接，确保不会带出 HTML 注入。"""
    raw = "" if text is None else str(text)
    if not keyword or not raw:
        return escape(raw)
    return mark_safe(
        _mark_pattern(keyword).sub(
            lambda m: f"<mark>{m.group(0)}</mark>", escape(raw)
        )
    )


def _semantic_scores(keyword, min_score=0.06, topk=30):
    """用 TF-IDF 向量索引给候选文档打分，返回 {(kind, id): score}。

    向量库不可用时返回空字典，搜索自动退化为纯字面匹配，不影响可用性。
    """
    try:
        from apps.nlp.corpus import get_index

        hits = get_index().search(keyword, topk=topk, min_score=min_score)
    except Exception:  # 索引构建异常时保底走字面搜索
        return {}
    return {(hit["doc"]["kind"], hit["doc"]["id"]): hit["score"] for hit in hits}


def _collect(model, keyword, fields, filters, order, limit):
    """字面匹配：多个字段 OR 起来做一次 icontains 查询，再按栏目规则排序取前 N 条。"""
    condition = Q()
    for field in fields:
        condition |= Q(**{f"{field}__icontains": keyword})
    return list(
        model.objects.filter(**filters).filter(condition).order_by(*order)[:limit]
    )


def _merge_semantic(kind, literal_items, scores, model, extra_filter=None):
    """把语义召回但字面未命中的文档补进候选，并按相关度重排。

    语义命中缺失的对象一次性 ``pk__in`` 批量取回，避免逐条命中各发一次查询；
    字面命中但语义未命中的文档相关度记 0，仍保留在结果里，
    保证原有的精确匹配不会因为换算法而丢失。
    """
    literal_ids = {item.pk for item in literal_items}
    pairs = [(item, scores.get((kind, item.pk), 0.0)) for item in literal_items]

    missing = [
        (pk, score)
        for (hit_kind, pk), score in scores.items()
        if hit_kind == kind and pk not in literal_ids
    ]
    if missing:
        query = model.objects.filter(pk__in=[pk for pk, _ in missing])
        if extra_filter:
            query = query.filter(**extra_filter)
        found = {obj.pk: obj for obj in query}
        pairs.extend(
            (found[pk], score) for pk, score in missing if pk in found
        )

    pairs.sort(key=lambda pair: pair[1], reverse=True)
    return pairs


def _hl_news(obj, keyword):
    obj.hl_title = _highlight(obj.title, keyword)
    obj.hl_summary = _highlight(obj.display_summary, keyword)


def _hl_activity(obj, keyword):
    obj.hl_title = _highlight(obj.title, keyword)
    obj.hl_summary = _highlight(obj.summary or obj.content[:80], keyword)


def _hl_department(obj, keyword):
    obj.hl_name = _highlight(obj.name, keyword)
    obj.hl_summary = _highlight(obj.brief or obj.intro[:80], keyword)


# 三个板块的检索规则集中在一处，新增栏目只需加一行
SEARCH_GROUPS = [
    {
        "label": "资讯", "kind": "news", "model": NewsArticle,
        "fields": ("title", "summary", "content"),
        "filters": {"is_published": True},
        "order": ("-is_pinned", "-published_at"), "limit": 20,
        "highlighter": _hl_news,
    },
    {
        "label": "活动", "kind": "activity", "model": Activity,
        "fields": ("title", "summary", "content", "location"),
        "filters": {"is_published": True},
        "order": ("-start_date", "-id"), "limit": 20,
        "highlighter": _hl_activity,
    },
    {
        "label": "部门", "kind": "dept", "model": Department,
        "fields": ("name", "brief", "intro", "duties"),
        "filters": {"is_active": True},
        "order": ("sort", "id"), "limit": 12,
        "highlighter": _hl_department,
    },
]


def search(request):
    """全站搜索：字面匹配 + TF-IDF 向量召回，按语义相关度排序。"""
    keyword = (request.GET.get("q") or "").strip()
    groups = []
    total = 0
    semantic_hits = 0

    if keyword:
        scores = _semantic_scores(keyword)

        for spec in SEARCH_GROUPS:
            literal = _collect(
                spec["model"], keyword, spec["fields"],
                spec["filters"], spec["order"], spec["limit"],
            )
            pairs = _merge_semantic(
                spec["kind"], literal, scores, spec["model"], spec["filters"],
            )
            for obj, score in pairs:
                spec["highlighter"](obj, keyword)
                obj.score = round(score, 3)
            items = [obj for obj, _ in pairs]
            groups.append((spec["label"], spec["kind"], items))
            total += len(items)

        semantic_hits = len(scores)

    return render(request, "search.html", {
        "keyword": keyword,
        "groups": groups,
        "total": total,
        "semantic_hits": semantic_hits,
    })


def page_not_found(request, exception):
    """404 页面：给出返回入口，避免默认英文报错页。"""
    return render(request, "404.html", status=404)


def permission_denied(request, exception):
    """403 页面：权限不足时给出返回入口，保持站点品牌。"""
    return render(request, "403.html", status=403)


def server_error(request):
    """500 页面：异常兜底，保持站点品牌与可返回路径。"""
    return render(request, "500.html", status=500)


def healthz(request):
    """健康检查：确认进程存活且数据库可读，供部署脚本与监控轮询。

    只返回极小的 JSON，不渲染模板、不做重查询，避免健康检查本身成为负担。
    """
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except Exception as exc:  # noqa: BLE001 - 健康检查需要吃掉所有异常并返回 503
        return JsonResponse({"status": "error", "detail": str(exc)[:120]}, status=503)
    return JsonResponse({"status": "ok"})


def robots_txt(request):
    """robots.txt：禁止后台被抓取，并指向本站 sitemap。"""
    lines = [
        "User-agent: *",
        "Disallow: /admin/",
        "Disallow: /search/",
        "Disallow: /member/points/",
        "Disallow: /healthz/",
        "Allow: /",
        "",
        f"Sitemap: {request.build_absolute_uri('/sitemap.xml')}",
    ]
    return HttpResponse("\n".join(lines), content_type="text/plain; charset=utf-8")