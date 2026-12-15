# -*- coding: utf-8 -*-
"""性能优化点的回归测试。

覆盖四件事：表单/接口的整数参数裁剪、关键词高亮不破转义、
语义补全的批量查询、语料索引与资讯 AI 摘要的缓存命中。
"""

from unittest import mock

from django.core.cache import cache
from django.test import TestCase

from apps.news.models import NewsArticle
from apps.news.views import _ai_facets
from apps.nlp import corpus
from apps.nlp.views import _clamped_int
from csaw_web.views import _highlight, _merge_semantic


def _reset_index_cache():
    corpus._cache.update(fingerprint=None, index=None, checked_at=0.0)


class ClampedIntTests(TestCase):
    """topk / n 这类展示型参数越界时裁剪，非法输入回落到默认值。"""

    def test_upper_bound(self):
        self.assertEqual(_clamped_int("999", 10, 1, 30), 30)

    def test_lower_bound(self):
        self.assertEqual(_clamped_int("0", 10, 1, 30), 1)

    def test_invalid_text(self):
        self.assertEqual(_clamped_int("abc", 10, 1, 30), 10)

    def test_missing_value(self):
        self.assertEqual(_clamped_int(None, 10, 1, 30), 10)


class HighlightTests(TestCase):
    def test_marks_keyword_and_escapes_markup(self):
        html = str(_highlight("返乡<script>实践队", "实践"))
        self.assertIn("<mark>实践</mark>", html)
        self.assertNotIn("<script>", html)


class MergeSemanticTests(TestCase):
    """语义命中里字面未命中的文档，应一次性批量取回而不是逐条查库。"""

    @classmethod
    def setUpTestData(cls):
        cls.articles = [
            NewsArticle.objects.create(title=f"实践稿件{i}", content="志愿服务内容")
            for i in range(3)
        ]

    def test_missing_objects_fetched_with_single_query(self):
        scores = {
            ("news", article.pk): 0.4 + i * 0.1
            for i, article in enumerate(self.articles)
        }
        literal = [self.articles[0]]

        with self.assertNumQueries(1):
            pairs = _merge_semantic(
                "news", literal, scores, NewsArticle, {"is_published": True}
            )

        self.assertEqual(len(pairs), 3)
        # 按相关度倒序，字面命中的那篇分数最低，排在最后
        self.assertEqual(pairs[0][0].pk, self.articles[2].pk)
        self.assertEqual(pairs[-1][0].pk, self.articles[0].pk)

    def test_no_extra_query_when_all_literal(self):
        scores = {("news", self.articles[0].pk): 0.5}
        with self.assertNumQueries(0):
            pairs = _merge_semantic(
                "news", [self.articles[0]], scores, NewsArticle, {"is_published": True}
            )
        self.assertEqual(len(pairs), 1)


class CorpusCacheTests(TestCase):
    """数据指纹在有效期内应直接命中，稳态下不再查库。"""

    def setUp(self):
        _reset_index_cache()

    def tearDown(self):
        _reset_index_cache()

    def test_second_call_within_ttl_issues_no_query(self):
        first = corpus.get_index()
        with self.assertNumQueries(0):
            second = corpus.get_index()
        self.assertIs(first, second)

    def test_stats_reuses_given_index(self):
        index = corpus.get_index()
        with self.assertNumQueries(0):
            stats = corpus.corpus_stats(index)
        self.assertEqual(stats["documents"], len(index.documents))


class NewsAiCacheTests(TestCase):
    """同一篇正文的摘要与关键词只算一次，第二次直接命中缓存。"""

    @classmethod
    def setUpTestData(cls):
        cls.article = NewsArticle.objects.create(
            title="暑期返乡实践总结", content="实践团队走访景区，完成游客问卷六百余份。"
        )

    def setUp(self):
        cache.clear()

    def tearDown(self):
        cache.clear()

    def test_summary_computed_once(self):
        fake_summary = mock.MagicMock(
            return_value={"summary": "实践团队完成问卷。", "sentences": [], "compression": 0.5}
        )
        fake_keywords = mock.MagicMock(return_value={"keywords": [{"word": "实践", "score": 0.5}]})

        with mock.patch("apps.nlp.tfidf.textrank_summary", fake_summary), \
                mock.patch("apps.nlp.tfidf.extract_keywords", fake_keywords):
            first = _ai_facets(self.article)
            second = _ai_facets(self.article)

        self.assertEqual(fake_summary.call_count, 1)
        self.assertEqual(fake_keywords.call_count, 1)
        self.assertEqual(first, second)
        self.assertEqual(first[0], "实践团队完成问卷。")
