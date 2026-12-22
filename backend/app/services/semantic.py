"""Small offline TF-IDF/LSA embedding space shared by all cities."""
import re
from collections import Counter
from functools import lru_cache

import numpy as np

# Domain co-occurrence contexts, independent of document IDs and destination.
CONTEXTS = (
    "美食 特色 小吃 地道 风味 好吃 吃饭 吃点 吃啥 吃什么 尝尝 填肚子 餐馆 饭店 美味",
    "早餐 早点 早饭 清晨 早上 早茶 早起 一大早 早市 小吃",
    "面食 面条 面馆 午餐 热汤 汤面 吃面",
    "休闲 散步 轻松 漫步 溜达 慢走 闲逛 走走 放松 遛弯 透气 透透气",
    "滨水 自然风光 湖边 湖畔 沿湖 水边 江边 河边 河畔 吹风 吹吹风 散步 湖景",
    "室内 博物馆 展览 展馆 看展 雨天 下雨 躲雨 避雨 雨季 不淋雨 场馆 展厅 室内活动",
    "历史文化 展览 近代史 战争 文物 史料 历史 博物馆 古代 文化遗产",
    "街区 小众 市井 老城 老巷 巷子 小巷 胡同 老街 街巷 建筑 居民 本地人 烟火气",
    "父母 长辈 老人 爸妈 轻松 少走路 省力 不爬山 休息 不累",
    "参观 预约 闭馆 开放时间 门票 入场 订票 入口 出口",
)


def terms(text):
    return Counter(w[i:i+2] for w in re.findall(r"[\w]+", text.lower())
                   for i in range(len(w)-1))


def normalize(x):
    return x / np.maximum(np.linalg.norm(x, axis=-1, keepdims=True), 1e-12)


class Space:
    def __init__(self, documents):
        corpus = [terms(d) for d in (*documents, *CONTEXTS)]
        self.vocab = {t: i for i, t in enumerate(sorted(set().union(*corpus)))}
        matrix = np.stack([self.vector(row) for row in corpus])
        self.idf = np.log((len(corpus)+1) / (1 + (matrix > 0).sum(axis=0))) + 1
        matrix = normalize(matrix * self.idf)
        # Propagate vocabulary through shared intent contexts before factorization.
        topics = matrix[len(documents):]
        links = matrix[:len(documents)] @ topics.T
        matrix[:len(documents)] = normalize(
            matrix[:len(documents)] + 0.85 * normalize(links) @ topics
        )
        # Diagonalize the small document Gram matrix instead of a vocabulary-sized one.
        values, basis = np.linalg.eigh(matrix @ matrix.T)
        k = min(16, len(corpus)-1, int((values > 1e-8).sum()))
        self.projection = (matrix.T @ basis[:, -k:]) / np.sqrt(values[-k:])
        self.docs = normalize(matrix[:len(documents)] @ self.projection)

    def vector(self, bag):
        out = np.zeros(len(self.vocab))
        for t, weight in bag.items():
            if t in self.vocab:
                out[self.vocab[t]] = weight
        return out

    def similarity(self, weights):
        query = (self.vector(weights) * self.idf) @ self.projection
        if np.linalg.norm(query) < 1e-8:
            return np.zeros(len(self.docs))
        return self.docs @ normalize(query)


@lru_cache(maxsize=2)
def fit(documents):
    return Space(documents)


def retrieve(documents, weights):
    return fit(documents).similarity(weights)

