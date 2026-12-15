"""中文分词与词性标注的基础封装。

把 jieba 的调用集中在这里，便于统一维护自定义词典、停用词与
分词粒度；上层算法（关键词、检索、摘要）只依赖本模块给出的
词元序列，不直接接触 jieba。
"""

import re
import logging

import jieba
import jieba.posseg as pseg

# jieba 默认会把加载词典的过程打到 DEBUG 日志，Django 下会污染控制台输出
jieba.setLogLevel(logging.WARNING)

# ---------------------------------------------------------------------------
# 领域自定义词典
# 通用词典会把「武隆大学生联谊会」切成「武隆 / 大学生 / 联谊会」，
# 在检索与关键词场景下，机构名、地名、项目名应当作为一个整体词元。
# 词频给高一些（2000），保证优先成词而不是被继续切分。
# ---------------------------------------------------------------------------
DOMAIN_WORDS = {
    # 词条: (词频, 词性)
    "武隆": (3000, "ns"),
    "武隆区": (3000, "ns"),
    "武隆大学生联谊会": (5000, "nt"),
    "大学生联谊会": (4000, "nt"),
    "联谊会": (3000, "nt"),
    "团区委": (2500, "nt"),
    "共青团": (2500, "nt"),
    "学联": (2500, "nt"),
    "青炬仙山": (2500, "nz"),
    "仙女山": (2500, "ns"),
    "天生三桥": (2500, "ns"),
    "芙蓉洞": (2500, "ns"),
    "白马山": (2000, "ns"),
    "芙蓉江": (2000, "ns"),
    "喀斯特": (2000, "n"),
    "渝东南": (2000, "ns"),
    "返乡": (2500, "v"),
    "返家乡": (2500, "v"),
    "三下乡": (2500, "nz"),
    "社会实践": (2500, "n"),
    "志愿服务": (2500, "n"),
    "志愿者": (2000, "n"),
    "乡村振兴": (2500, "n"),
    "文旅": (2000, "n"),
    "二课": (2000, "nz"),
    "素质拓展": (2000, "n"),
    "会员编号": (2000, "n"),
    "积分": (2000, "n"),
    "招新": (2000, "v"),
    "换届": (2000, "v"),
    "交流会": (2000, "n"),
    "宣讲会": (2000, "n"),
    "研学": (2000, "v"),
    "支教": (2000, "v"),
    "敬老": (2000, "v"),
    "助学": (2000, "v"),
}

for _word, (_freq, _tag) in DOMAIN_WORDS.items():
    jieba.add_word(_word, freq=_freq, tag=_tag)

# ---------------------------------------------------------------------------
# 停用词：只保留语言功能词与极泛化的词，业务实词（活动、志愿、积分等）
# 一律保留，否则关键词与检索都会丢信息。
# ---------------------------------------------------------------------------
STOPWORDS = set(
    """
    的 了 和 与 及 或 是 在 有 我 我们 你 你们 他 他们 她 它 这 那 这个 那个 这些 那些 这样 那样
    一个 一种 一些 一样 一直 为 为了 对 对于 从 到 把 被 让 给 向 于 以 以及 并 并且 而 而且
    但 但是 如果 因为 所以 因此 虽然 然而 也 都 就 才 又 再 还 还是 只是 已经 正在 将 会 能
    可以 能够 应该 需要 通过 进行 相关 有关 其他 其中 目前 同时 由于 根据 关于 等 等等 之 其
    此 该 各 每 大家 自己 方面 情况 什么 怎么 如何 这里 那里 之后 之前 当时 现在 没有 不是
    就是 非常 十分 比较 更加 特别 主要 重要 我们 你们 他们 一下 一定 一起 不断 进一步 以及
    上午 下午 晚上 今年 去年 明年 今天 昨天 明天 期间 过程 方面 问题 内容 有关 各项 各项
    """.split()
)

# 参与关键词统计的词性：名词类、动名词、形容词、英文与简称
CONTENT_POS = {"n", "nr", "ns", "nt", "nz", "ng", "vn", "v", "vd", "a", "an", "ag", "eng", "j", "l", "i"}

POS_NAMES = {
    "n": "名词", "nr": "人名", "ns": "地名", "nt": "机构名", "nz": "专有名词", "ng": "名词性语素",
    "v": "动词", "vn": "动名词", "vd": "副动词", "a": "形容词", "an": "名形词", "ag": "形容词性语素",
    "eng": "英文", "j": "简称", "l": "习用语", "i": "成语", "m": "数词", "q": "量词",
    "d": "副词", "p": "介词", "c": "连词", "u": "助词", "uj": "助词", "ul": "助词", "uz": "助词",
    "ud": "助词", "ug": "助词", "uv": "助词", "r": "代词", "w": "标点", "x": "其他",
    "t": "时间词", "s": "处所词", "f": "方位词", "y": "语气词", "o": "拟声词", "e": "叹词",
    "z": "状态词", "h": "前缀", "k": "后缀", "g": "语素", "zg": "状态词",
}

# 句末与分句标点：用于句子切分
SENTENCE_SPLIT = re.compile(r"[。！？!?；;\n\r]+")
NUMERIC_ONLY = re.compile(r"^[\d\.%:/-]+$")


def segment(text, with_pos=True):
    """对文本做分词，返回 (词, 词性) 列表；关闭词性时词性统一为 None。"""
    text = (text or "").strip()
    if not text:
        return []
    if with_pos:
        return [(item.word.strip(), item.flag) for item in pseg.cut(text) if item.word.strip()]
    return [(word.strip(), None) for word in jieba.cut(text) if word.strip()]


def cut(text):
    """只取词元，供检索向量使用。"""
    return [word for word, _ in segment(text, with_pos=False)]


def is_meaningful(word, flag=None, min_len=2):
    """判断一个词是否值得进入关键词或向量：长度、停用词、纯数字、词性。"""
    if not word or len(word) < min_len:
        return False
    if word in STOPWORDS:
        return False
    if NUMERIC_ONLY.match(word):
        return False
    if flag is not None and flag not in CONTENT_POS:
        return False
    return True


def content_words(text, min_len=2):
    """抽出参与统计的实词词元，保留顺序。"""
    return [w for w, f in segment(text) if is_meaningful(w, f, min_len)]


def split_sentences(text):
    """按中文句末标点与换行切句，过滤过短的碎片。"""
    text = (text or "").replace("\r\n", "\n").strip()
    if not text:
        return []
    raw = SENTENCE_SPLIT.split(text)
    sentences = []
    for part in raw:
        cleaned = part.strip().strip("，,、：:　 ")
        if len(cleaned) >= 4:
            sentences.append(cleaned)
    return sentences or ([text.strip()] if text.strip() else [])


def pos_name(flag):
    """词性英文标记转中文名称，用于界面展示。"""
    return POS_NAMES.get(flag, flag or "其他")
