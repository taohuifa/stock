# -*- coding: utf-8 -*-
"""波动路径：为合成层提供与标签同窗口的 σ。

sigma_rolling : 因果滚动 σ，只用「标签窗口已结束」的已实现标签
HarVol        : HAR 分解预测日均绝对偏差，按 √T 放大到标签窗口
"""
from __future__ import annotations


def _sample_std(xs):
    m = sum(xs) / float(len(xs))
    return (sum((x - m) ** 2 for x in xs) / float(len(xs) - 1)) ** 0.5


def sigma_rolling(rows, window=120):
    """与 rows 对齐的 σ 列表；已实现标签不足两行时为 None。"""
    out = []
    realized = []
    ptr = 0
    for row in rows:
        while ptr < len(rows) and rows[ptr]["label_end_idx"] <= row["i"]:
            realized.append(rows[ptr]["y"])
            ptr += 1
        if len(realized) < 2:
            out.append(None)
        else:
            out.append(_sample_std(realized[-window:]))
    return out


class HarVol(object):
    """HAR 分解：用日/周/月均绝对偏差预测下一日 |r|，再按 √T 放大。

    σ_T = √T × 1.2533 × MAD（正态假设下 MAD → σ 的换算系数）。
    """

    KEYS = ("har_d", "har_w", "har_m")
    MAD_TO_SIGMA = 1.2533

    def __init__(self, l2=0.01, lr=0.05, iters=800):
        self.l2 = l2
        self.lr = lr
        self.iters = iters
        self.scaler = None
        self.head = None

    def _vec(self, row):
        z = self.scaler.transform(row)
        return [z[k] for k in self.KEYS] + [1.0]

    def fit(self, rows):
        from forecast_pipeline.distribution import _Linear
        from forecast_pipeline.splitter import Standardizer

        self.scaler = Standardizer(list(self.KEYS)).fit(rows)
        X, y = [], []
        for cur, nxt in zip(rows, rows[1:]):
            X.append(self._vec(cur))
            y.append(abs(nxt["r1"]))
        self.head = _Linear("mse", self.l2, self.lr, self.iters).fit(X, y)
        return self

    def predict(self, row, horizon):
        mad = max(0.0, self.head.predict(self._vec(row)))
        return (float(horizon) ** 0.5) * self.MAD_TO_SIGMA * mad
