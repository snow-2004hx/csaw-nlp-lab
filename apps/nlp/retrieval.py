"""TF-IDF 向量空间检索。

把语料库里的每篇文档表示成「词 → 权重」的稀疏向量，
查询串同样向量化后，用余弦相似度衡量语义接近程度并排序。

与数据库 LIKE 的差别：LIKE 要求字面连续出现，
向量检索按词元共现打分，标题命中权重更高，可以给出相关度排序。
"""

import math
from collections import Counter

from .tokenizer import cut, is_meaningful, segment


def _term_frequency(tokens):
    """词频统计，并做长度归一化，避免长文档天然占优。"""
    counts = Counter(tokens)
    total = sum(counts.values()) or 1
    return {term: count / total for term, count in counts.items()}


class TfidfIndex:
    """轻量 TF-IDF 索引：构建一次，多次查询。"""

    def __init__(self, documents, title_boost=2):
        self.documents = documents
        self.title_boost = title_boost
        self.idf = {}
        self.vectors = []
        self.doc_tokens = []

    def build(self):
        doc_freq = Counter()
        for doc in self.documents:
            # 标题重复计入，提升标题词的权重（title_boost 倍）
            tokens = cut(doc.get("title", "")) * self.title_boost + cut(
                f"{doc.get('summary', '')} {doc.get('content', '')}"
            )
            tokens = [t for t in tokens if is_meaningful(t, None, min_len=2)]
            self.doc_tokens.append(tokens)
            for term in set(tokens):
                doc_freq[term] += 1

        total_docs = max(len(self.documents), 1)
        self.idf = {
            term: math.log((1 + total_docs) / (1 + freq)) + 1.0
            for term, freq in doc_freq.items()
        }
        self.vectors = [self._vectorize(tokens) for tokens in self.doc_tokens]
        return self

    def _vectorize(self, tokens):
        """词频 × IDF，再 L2 归一化，之后余弦退化为点积。"""
        tf = _term_frequency(tokens)
        vec = {}
        for term, freq in tf.items():
            weight = freq * self.idf.get(term, math.log(1 + max(len(self.documents), 1)) + 1.0)
            if weight:
                vec[term] = weight
        norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
        return {term: v / norm for term, v in vec.items()}

    def query_vector(self, query):
        """查询串向量化：词元过滤后复用同一套 IDF。"""
        tokens = [t for t in cut(query) if is_meaningful(t, None, min_len=2)]
        return self._vectorize(tokens), tokens

    def search(self, query, topk=8, min_score=0.01):
        """返回按余弦相似度降序的命中列表，附命中词与贡献度。"""
        query = (query or "").strip()
        if not query or not self.vectors:
            return []
        vec, tokens = self.query_vector(query)
        if not vec:
            return []

        results = []
        for doc, doc_vec in zip(self.documents, self.vectors):
            if not doc_vec:
                continue
            shared = [term for term in vec if term in doc_vec]
            if not shared:
                continue
            score = sum(vec[term] * doc_vec[term] for term in shared)
            # 栏目先验：资讯与活动是主线内容，部门页篇幅短、词密度高，
            # 乘一个小于 1 的系数，避免短文档仅靠密度挤占前排。
            score *= doc.get("prior", 1.0)
            if score < min_score:
                continue
            hits = sorted(shared, key=lambda t: vec[t] * doc_vec[t], reverse=True)[:5]
            results.append({
                "doc": doc,
                "score": round(score, 4),
                "hits": hits,
                "matched": len(shared),
                "coverage": round(len(shared) / max(len(vec), 1), 3),
            })
        results.sort(key=lambda item: item["score"], reverse=True)
        return results[:max(1, int(topk))]
