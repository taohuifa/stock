# -*- coding: utf-8 -*-
"""收益分布预测：分位数头（pinball）+ 均值头（MSE），纯标准库实现。

输出 P10 / P50 / P90 与 E[r]，供合成层计算优势比与失效位。
特征标准化复用切分器的 Standardizer（只在训练折拟合）。
"""
from __future__ import annotations

from forecast_pipeline.splitter import Standardizer


class _Linear(object):
    """带偏置的线性模型，梯度下降拟合。"""

    def __init__(self, loss, l2=0.01, lr=0.05, iters=800):
        self.loss = loss          # "pinball" | "mse"
        self.l2 = l2
        self.lr = lr
        self.iters = iters
        self.w = None

    def _grad(self, x, y, pred, alpha):
        if self.loss == "mse":
            return [(pred - y) * xi for xi in x]
        e = y - pred
        slope = alpha if e > 0 else (alpha - 1.0)
        return [-slope * xi for xi in x]

    def fit(self, X, y, alpha=0.5):
        d = len(X[0])
        w = [0.0] * d
        n = float(len(X))
        for _ in range(self.iters):
            grad = [0.0] * d
            for x, yy in zip(X, y):
                pred = sum(wi * xi for wi, xi in zip(w, x))
                g = self._grad(x, yy, pred, alpha)
                for k in range(d):
                    grad[k] += g[k]
            for k in range(d):
                w[k] -= self.lr * (grad[k] / n + self.l2 * w[k])
        self.w = w
        return self

    def predict(self, x):
        return sum(wi * xi for wi, xi in zip(self.w, x))


class DistributionModel(object):
    """分位数 + 均值联合输出；分位数强制单调。"""

    def __init__(self, keys, alphas=(0.10, 0.50, 0.90), l2=0.01, lr=0.05, iters=800):
        self.keys = list(keys)
        self.alphas = tuple(alphas)
        self.l2 = l2
        self.lr = lr
        self.iters = iters
        self.scaler = None
        self.quantiles = {}
        self.mean_head = None

    def _vec(self, row):
        z = self.scaler.transform(row)
        return [z[k] for k in self.keys] + [1.0]

    def fit(self, rows, y_key="y"):
        self.scaler = Standardizer(self.keys).fit(rows)
        X = [self._vec(r) for r in rows]
        y = [r[y_key] for r in rows]
        self.quantiles = {
            a: _Linear("pinball", self.l2, self.lr, self.iters).fit(X, y, alpha=a)
            for a in self.alphas
        }
        self.mean_head = _Linear("mse", self.l2, self.lr, self.iters).fit(X, y)
        return self

    def predict(self, row):
        x = self._vec(row)
        qs = sorted(self.quantiles[a].predict(x) for a in self.alphas)
        out = {"mean": self.mean_head.predict(x)}
        for name, val in zip(("p10", "p50", "p90"), qs):
            out[name] = val
        return out
