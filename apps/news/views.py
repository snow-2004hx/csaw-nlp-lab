import hashlib

from django.core.cache import cache
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import get_object_or_404, render

from .models import NewsArticle

AI_CACHE_SECONDS = 60 * 60 * 6


def _ai_facets(article):
    """资讯详情页的 AI 摘要与关键词；按正文内容哈希缓存，改稿后自动失效。

    TextRank 与 TF-IDF 在同一篇长文上要跑几百毫秒，正文没变时没必要每次重算。
    """
    plain = f"{article.title}。{article.content}"
    digest = hashlib.md5(plain.encode("utf-8")).hexdigest()[:16]
    cache_key = f"news:ai:{digest}"
    cached = cache.get(cache_key)
    if cached is not None:
        return cached

    from apps.nlp.tfidf import extract_keywords, textrank_summary

    facets = (
        textrank_summary(plain, max_sentences=3)["summary"],
        extract_keywords(plain, topk=8)["keywords"],
    )
    cache.set(cache_key, facets, AI_CACHE_SECONDS)
    return facets


def news_list(request):
    """资讯列表：支持关键词检索，置顶优先、按发布时间倒序，每页 8 条。"""
    keyword = request.GET.get("q", "").strip()
    articles = NewsArticle.objects.filter(is_published=True)
    if keyword:
        articles = articles.filter(
            Q(title__icontains=keyword)
            | Q(summary__icontains=keyword)
            | Q(content__icontains=keyword)
        )
    page_obj = Paginator(articles, 8).get_page(request.GET.get("page"))
    return render(request, "news/list.html", {
        "page_obj": page_obj,
        "keyword": keyword,
    })


def news_detail(request, pk):
    """资讯详情：附带上一篇 / 下一篇与 3 条相关推荐。"""
    article = get_object_or_404(NewsArticle, pk=pk, is_published=True)
    base = NewsArticle.objects.filter(is_published=True).exclude(pk=pk)

    # 上一篇 = 发布时间更早的最近一篇；下一篇 = 发布时间更晚的最近一篇
    prev_article = (
        base.filter(published_at__lt=article.published_at)
        .order_by("-published_at", "-id")
        .first()
    )
    next_article = (
        base.filter(published_at__gt=article.published_at)
        .order_by("published_at", "id")
        .first()
    )
    related = base.exclude(pk__in=[p.pk for p in (prev_article, next_article) if p])[:3]

    # 详情页附带的 NLP 结果：TextRank 摘要与 TF-IDF 关键词
    ai_summary, ai_keywords = "", []
    try:
        ai_summary, ai_keywords = _ai_facets(article)
    except Exception:  # 算法异常不影响正文展示
        pass

    return render(request, "news/detail.html", {
        "article": article,
        "prev_article": prev_article,
        "next_article": next_article,
        "related": related,
        "ai_summary": ai_summary,
        "ai_keywords": ai_keywords,
    })
