"""TF-IDF 关键词提取与 TextRank 抽取式摘要。

两个算法的实现都不依赖 sklearn / numpy，全部用标准库完成，
便于在报告里逐行讲清原理：

1. TF-IDF 关键词：以「句子」为统计单元估算 IDF，
   权重 = 词频占比 × IDF × 词性加权系数；
2. TextRank 摘要：句子作为节点，句子间相似度为边权，
   叠加阻尼系数做 PageRank 迭代，取分值最高的若干句
   按原文顺序还原成摘要。
"""

import math
from collections import Counter

from .tokenizer import (
    content_words,
    cut,
    is_meaningful,
    pos_name,
    segment,
    split_sentences,
)

# 词性权重：专名与机构名更能代表主题，给予更高系数
POS_WEIGHT = {
    "nz": 1.30, "nt": 1.25, "nr": 1.20, "ns": 1.20,
    "n": 1.10, "vn": 1.05, "v": 1.00, "a": 1.00, "eng": 1.00, "j": 1.05,
}


def _idf_from_sentences(sentences):
    """把文档的每个句子当成一篇小文档，估算每个词的逆文档频率。"""
    doc_freq = Counter()
    for sentence in sentences:
        for word in set(content_words(sentence)):
            doc_freq[word] += 1
    total = max(len(sentences), 1)
    return {word: math.log((1 + total) / (1 + freq)) + 1.0 for word, freq in doc_freq.items()}


def extract_keywords(text, topk=10):
    """TF-IDF 关键词提取。

    返回 dict：keywords 为 [{word, weight, count, pos, pos_name}]（按权重降序），
    另附统计信息供界面与报告使用。
    """
    text = (text or "").strip()
    sentences = split_sentences(text)
    tokens = [(w, f) for w, f in segment(text) if is_meaningful(w, f)]

    if not tokens:
        return {"keywords": [], "word_count": 0, "sentence_count": len(sentences), "unique_terms": 0}

    idf = _idf_from_sentences(sentences)
    raw_count = Counter(word for word, _ in tokens)
    total = sum(raw_count.values())
    flag_of = {}
    for word, flag in tokens:
        flag_of.setdefault(word, flag)

    scored = []
    for word, count in raw_count.items():
        tf = count / total
        weight_idf = idf.get(word, math.log(1 + max(len(sentences), 1)) + 1.0)
        weight_pos = POS_WEIGHT.get(flag_of[word], 1.0)
        scored.append((word, tf * weight_idf * weight_pos, count, flag_of[word]))

    scored.sort(key=lambda item: item[1], reverse=True)
    top = scored[:max(1, int(topk))]
    # 归一化到 0~1，便于界面画条形图
    peak = top[0][1] if top else 1.0
    keywords = [
        {
            "word": word,
            "weight": round(score, 4),
            "ratio": round(score / peak, 3) if peak else 0,
            "count": count,
            "pos": flag,
            "pos_name": pos_name(flag),
        }
        for word, score, count, flag in top
    ]
    return {
        "keywords": keywords,
        "word_count": total,
        "sentence_count": len(sentences),
        "unique_terms": len(raw_count),
    }


def _sentence_vectors(sentences):
    """句子 → 单位向量：词频 × 句子级 IDF，再做 L2 归一化以便余弦。"""
    idf = _idf_from_sentences(sentences)
    vectors = []
    for sentence in sentences:
        counts = Counter(content_words(sentence))
        if not counts:
            vectors.append({})
            continue
        total = sum(counts.values())
        vec = {w: (c / total) * idf.get(w, 1.0) for w, c in counts.items()}
        norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
        vectors.append({w: v / norm for w, v in vec.items()})
    return vectors


def _cosine(vec_a, vec_b):
    """两个稀疏向量的余弦相似度（已归一化，直接点积）。"""
    if not vec_a or not vec_b:
        return 0.0
    if len(vec_a) > len(vec_b):
        vec_a, vec_b = vec_b, vec_a
    return sum(value * vec_b.get(term, 0.0) for term, value in vec_a.items())


def textrank_summary(text, max_sentences=3, damping=0.85, iterations=50, eps=1e-6):
    """TextRank 抽取式摘要。

    参数：
        max_sentences 摘要保留的句子数；
        damping       PageRank 阻尼系数，通常 0.85；
        iterations    最大迭代轮数；
        eps           收敛阈值（两次迭代分值最大变化）。
    返回 dict：summary / picks / sentence_count / iterations / converged。
    """
    sentences = split_sentences(text)
    keep = max(1, int(max_sentences))
    if not sentences:
        return {"summary": "", "picks": [], "sentence_count": 0,
                "iterations": 0, "converged": True, "candidates": []}
    if len(sentences) <= keep:
        picks = [{"index": i + 1, "text": s, "score": 1.0} for i, s in enumerate(sentences)]
        return {"summary": "。".join(sentences) + "。", "picks": picks,
                "sentence_count": len(sentences), "iterations": 0,
                "converged": True, "candidates": picks}

    vectors = _sentence_vectors(sentences)
    n = len(sentences)

    # 相似度矩阵：同一句话互相不计分，低于阈值的边直接剪掉以降低噪声
    sim = [[0.0] * n for _ in range(n)]
    for i in range(n):
        for j in range(i + 1, n):
            value = _cosine(vectors[i], vectors[j])
            if value > 0.01:
                sim[i][j] = sim[j][i] = value
    out_sum = [sum(row) or 1.0 for row in sim]

    scores = [1.0 / n] * n
    converged = False
    used = 0
    for used in range(1, int(iterations) + 1):
        new_scores = [0.0] * n
        for i in range(n):
            incoming = 0.0
            for j in range(n):
                if sim[j][i] > 0:
                    incoming += sim[j][i] / out_sum[j] * scores[j]
            new_scores[i] = (1 - damping) / n + damping * incoming
        delta = max(abs(a - b) for a, b in zip(new_scores, scores))
        scores = new_scores
        if delta < eps:
            converged = True
            break

    peak = max(scores) or 1.0
    ranked = sorted(range(n), key=lambda i: scores[i], reverse=True)
    chosen = sorted(ranked[:keep])
    picks = [
        {
            "index": i + 1,
            "text": sentences[i],
            "score": round(scores[i] / peak, 3),
            "length": len(sentences[i]),
        }
        for i in chosen
    ]
    candidates = [
        {
            "index": i + 1,
            "text": sentences[i],
            "score": round(scores[i] / peak, 3),
            "picked": i in chosen,
        }
        for i in ranked
    ]
    summary = "。".join(sentences[i] for i in chosen) + "。"
    return {
        "summary": summary,
        "picks": picks,
        "candidates": candidates,
        "sentence_count": n,
        "iterations": used,
        "converged": converged,
        "compression": round(len(summary) / max(len(text.strip()), 1), 3),
    }


def tokenize_detail(text, topk=10):
    """界面用的分词明细：词、词性、是否停用、是否计入关键词。"""
    rows = []
    for word, flag in segment(text):
        rows.append({
            "word": word,
            "pos": flag,
            "pos_name": pos_name(flag),
            "kept": is_meaningful(word, flag),
        })
    return rows
