"""NLP 文本实验室：三个核心功能的界面入口与 JSON 接口。

页面用 GET 表单提交，服务端渲染结果，保证答辩现场不依赖前端框架
也能完整演示；同时保留 JSON 接口，便于用接口调试工具展示返回值。
"""

import json

from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods

from .corpus import corpus_stats, get_index
from .tfidf import extract_keywords, textrank_summary, tokenize_detail

SAMPLE_TEXT = (
    "12月13日，重庆市武隆区大学生联谊会在仙女山街道开展返乡大学生社会实践活动总结会。"
    "本次活动由团区委指导、联谊会实践活动中心承办，共有来自重庆大学、西南大学等高校的78名武隆籍学子参加。"
    "实践团队围绕乡村振兴与文旅融合主题，先后走访天生三桥、芙蓉洞与白马山景区，"
    "完成游客问卷620份，形成调研报告4篇，并为当地民宿与农家乐提供短视频推广建议30余条。"
    "总结会上，联谊会为12名表现突出的志愿者颁发优秀实践证书，并启动下一阶段的寒假返家乡支教招募。"
    "据实践活动中心介绍，2026年暑期返乡实践累计服务时长超过2400小时，"
    "相关活动被武隆区融媒体中心报道3次，形成了校地联动、青年反哺家乡的良好局面。"
)

SAMPLE_QUERY = "返乡大学生在景区做调研和志愿服务"


def _clamped_int(raw, default, low, high):
    """把表单/接口传入的整数参数裁剪到 [low, high]，非法值回落到默认值。"""
    try:
        return max(low, min(high, int(raw)))
    except (TypeError, ValueError):
        return default


def lab(request):
    """实验台首页：三个功能共用一个页面，用 tab 参数切换。"""
    tab = request.GET.get("tab", "seg")
    if tab not in ("seg", "search", "summary"):
        tab = "seg"

    # 语料索引整页只取一次：顶部统计与检索结果共用，避免重复构建
    index = get_index()
    context = {
        "tab": tab,
        "stats": corpus_stats(index),
        "sample_text": SAMPLE_TEXT,
        "sample_query": SAMPLE_QUERY,
    }

    if tab == "seg":
        text = request.GET.get("text", "").strip() or SAMPLE_TEXT
        topk = _clamped_int(request.GET.get("topk"), 10, 1, 30)
        result = extract_keywords(text, topk=topk)
        context.update({
            "text": text,
            "topk": topk,
            "tokens": tokenize_detail(text)[:120],
            "keyword_result": result,
            "submitted": "text" in request.GET,
        })

    elif tab == "search":
        query = request.GET.get("q", "").strip() or SAMPLE_QUERY
        topk = _clamped_int(request.GET.get("topk"), 8, 1, 20)
        hits = index.search(query, topk=topk)
        context.update({
            "query": query,
            "topk": topk,
            "hits": hits,
            "query_terms": index.query_vector(query)[1],
            "submitted": "q" in request.GET,
        })

    else:
        text = request.GET.get("text", "").strip() or SAMPLE_TEXT
        max_sentences = _clamped_int(request.GET.get("n"), 3, 1, 8)
        result = textrank_summary(text, max_sentences=max_sentences)
        context.update({
            "text": text,
            "max_sentences": max_sentences,
            "summary_result": result,
            "submitted": "text" in request.GET,
        })

    return render(request, "nlp/lab.html", context)


def _payload(request):
    """GET 取 query 参数，POST 优先解析 JSON，其次解析表单。"""
    if request.method == "POST":
        if request.content_type and "application/json" in request.content_type:
            try:
                return json.loads(request.body.decode("utf-8") or "{}")
            except json.JSONDecodeError:
                return {}
        return request.POST.dict()
    return request.GET.dict()


@csrf_exempt
@require_http_methods(["GET", "POST"])
def api_keywords(request):
    """接口一：分词与 TF-IDF 关键词提取。"""
    data = _payload(request)
    text = (data.get("text") or "").strip()
    if not text:
        return JsonResponse({"code": 400, "message": "text 不能为空", "data": None}, json_dumps_params={"ensure_ascii": False})
    topk = _clamped_int(data.get("topk"), 10, 1, 30)
    result = extract_keywords(text, topk=topk)
    return JsonResponse({
        "code": 200,
        "message": "ok",
        "data": {
            "tokens": tokenize_detail(text)[:120],
            "keywords": result["keywords"],
            "stats": {k: result[k] for k in ("word_count", "sentence_count", "unique_terms")},
        },
    }, json_dumps_params={"ensure_ascii": False})


@csrf_exempt
@require_http_methods(["GET", "POST"])
def api_search(request):
    """接口二：TF-IDF 向量语义检索。"""
    data = _payload(request)
    query = (data.get("q") or "").strip()
    if not query:
        return JsonResponse({"code": 400, "message": "q 不能为空", "data": None}, json_dumps_params={"ensure_ascii": False})
    topk = _clamped_int(data.get("topk"), 8, 1, 20)
    index = get_index()
    hits = index.search(query, topk=topk)
    return JsonResponse({
        "code": 200,
        "message": "ok",
        "data": {
            "query_terms": index.query_vector(query)[1],
            "total": len(hits),
            "results": [
                {
                    "kind": hit["doc"]["kind_label"],
                    "title": hit["doc"]["title"],
                    "url": hit["doc"]["url"],
                    "meta": hit["doc"]["meta"],
                    "score": hit["score"],
                    "hits": hit["hits"],
                    "coverage": hit["coverage"],
                }
                for hit in hits
            ],
        },
    }, json_dumps_params={"ensure_ascii": False})


@csrf_exempt
@require_http_methods(["GET", "POST"])
def api_summary(request):
    """接口三：TextRank 抽取式摘要生成。"""
    data = _payload(request)
    text = (data.get("text") or "").strip()
    if not text:
        return JsonResponse({"code": 400, "message": "text 不能为空", "data": None}, json_dumps_params={"ensure_ascii": False})
    max_sentences = _clamped_int(data.get("n"), 3, 1, 8)
    result = textrank_summary(text, max_sentences=max_sentences)
    return JsonResponse({"code": 200, "message": "ok", "data": result},
                        json_dumps_params={"ensure_ascii": False})
