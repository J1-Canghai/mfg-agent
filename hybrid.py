"""Keyword retrieval (BM25) and hybrid retrieval (vector + BM25, merged with RRF).

run_experiments.py imports tokenize, BM25 and hybrid_search from here,
so keep these names and signatures.
"""

import re

import jieba
import numpy as np


# words that appear in almost every question/chunk and only add noise to BM25
STOP = {"的", "了", "是", "什么", "怎么", "怎么办", "能", "不能", "能不能", "会",
        "要", "还", "还要", "就", "吗", "呢", "有", "可能", "哪些", "多少", "多",
        "做", "一下", "时候", "以后", "这台", "该", "应该", "先"}


def tokenize(text):
    w = jieba.lcut(text.lower())  # lower() so "Spindle" matches "spindle"
    return [i for i in w if i.strip() and i.isalnum() and i not in STOP]


class BM25:
    def __init__(self, docs, k1=1.5, b=0.75):
        self.docs = docs
        self.k1 = k1
        self.b = b
        self.N = len(docs)
        self.avgdl = sum(len(d) for d in docs) / self.N
        df = {}
        for i in docs:
            for j in set(i):
                df[j] = df.get(j, 0) + 1
        self.df = df

    def scores(self, query_tokens):
        n = np.zeros(self.N)
        for i, d in enumerate(self.docs):
            for w in query_tokens:
                f = d.count(w)
                if f == 0:
                    continue
                idf = (self.N - self.df[w] + 0.5) / (self.df[w] + 0.5) + 1
                n[i] += (
                    np.log(idf)
                    * f
                    * (self.k1 + 1)
                    / (f + self.k1 * (1 - self.b + self.b * len(d)/self.avgdl))
                )
        return n


def rrf(rankings, k=60):
    """Reciprocal Rank Fusion: an index ranked r-th (from 1) in a list gets 1 / (k + r)."""
    scores = {}
    for ranking in rankings:
        for pos, idx in enumerate(ranking):
            scores[idx] = scores.get(idx, 0) + 1 / (pos + 1 + k)
    return sorted(scores, key=scores.get, reverse=True)


_bm25_cache = {"chunks": None, "bm25": None}


def get_bm25(chunks):
    """Build the BM25 index once per chunk list instead of once per question."""
    if _bm25_cache["chunks"] is not chunks:
        _bm25_cache["chunks"] = chunks
        _bm25_cache["bm25"] = BM25([tokenize(c["text"]) for c in chunks])
    return _bm25_cache["bm25"]


def is_chinese(text):
    """True if the text contains a Chinese character. The manuals are English, so a
    Chinese question shares almost no words with them and BM25's ranking is noise."""
    return re.search(r"[\u4e00-\u9fff]", text) is not None


def hybrid_search(question, q_vec, chunks, vectors, k=5):
    """Top-k chunk indices: top-20 by cosine and top-20 by BM25, merged with RRF."""
    vec_scores = vectors @ q_vec
    vec_rank = list(np.argsort(vec_scores)[::-1][:20])

    # (zzh) write 2 lines here:
    #   if the question is Chinese (use is_chinese), skip BM25:
    #   return the first k items of vec_rank
    if is_chinese(question):
        return vec_rank[:k]
    bm25_scores = get_bm25(chunks).scores(tokenize(question))
    bm25_rank = list(np.argsort(bm25_scores)[::-1][:20])

    merged = rrf([vec_rank, bm25_rank])
    return merged[:k]



if __name__ == "__main__":
    docs = [["主轴", "过载", "主轴"], ["主轴", "润滑"], ["电池", "充电"]]
    bm = BM25(docs)
    print("N =", bm.N)  # 3
    print("avgdl =", bm.avgdl)  # (3+2+2)/3
    print("df =", bm.df)  # 主轴: 2, others: 1
    s = bm.scores(["主轴", "过载"])
    print("scores =", s)
