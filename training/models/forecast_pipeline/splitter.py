# -*- coding: utf-8 -*-
"""切分器：walk-forward + purge ≥ T + embargo。

泄漏是时序训练里最隐蔽的错误，所以全部集中在这一处：
  - purge 不得小于标签时间窗 T（否则训练标签会伸进测试区间）
  - 归一化变换器只在训练折拟合
"""
from __future__ import annotations


class Fold(object):
    """一折：train_idx / test_idx 为面板 rows 列表的下标。"""

    def __init__(self, train_idx, test_idx):
        self.train_idx = train_idx
        self.test_idx = test_idx


def make_folds(rows, train_days=500, test_days=60, step=60,
               purge=None, embargo=1, horizon=None):
    """生成 walk-forward 折序列。

    rows: 面板 rows（每行含 i / label_end_idx）。
    horizon: 标签时间窗 T；缺省时由首行推断。
    purge: 训练与测试之间剔除的行数；缺省 = horizon，且不得小于 horizon。
    embargo: purge 之后再额外空出的行数。
    """
    if not rows:
        return []
    if horizon is None:
        horizon = rows[0]["label_end_idx"] - rows[0]["i"]
    if purge is None:
        purge = horizon
    if purge < horizon:
        raise ValueError("purge(%d) 不得小于标签时间窗 T(%d)，否则训练标签泄漏进测试区间"
                         % (purge, horizon))
    if embargo < 0:
        raise ValueError("embargo 不得为负")

    folds = []
    t = train_days + purge + embargo
    while t + test_days <= len(rows):
        train_start = t - purge - embargo - train_days
        if train_start >= 0:
            folds.append(Fold(list(range(train_start, t - purge - embargo)),
                              list(range(t, t + test_days))))
        t += step
    return folds


def find_leakage(folds, rows):
    """返回泄漏清单：训练折中标签窗口伸进测试区间的折。空列表 = 无泄漏。"""
    bad = []
    for n, fold in enumerate(folds):
        max_label_end = max(rows[i]["label_end_idx"] for i in fold.train_idx)
        min_test_start = min(rows[i]["i"] for i in fold.test_idx)
        if max_label_end >= min_test_start:
            bad.append({"fold": n, "max_label_end": max_label_end,
                        "min_test_start": min_test_start})
    return bad


class Standardizer(object):
    """只允许用训练折拟合的标准化变换器。

    fit 之后统计量即冻结；transform 不写回、不更新统计量，
    因此测试折数据不可能回灌进训练统计量。
    """

    def __init__(self, keys):
        self.keys = list(keys)
        self.stats = None

    def fit(self, rows):
        stats = {}
        for k in self.keys:
            xs = [r[k] for r in rows]
            m = sum(xs) / float(len(xs))
            var = sum((x - m) ** 2 for x in xs) / float(len(xs) - 1) if len(xs) > 1 else 0.0
            std = var ** 0.5
            stats[k] = {"mean": m, "std": std if std > 0 else 1.0}
        self.stats = stats
        return self

    def transform(self, row):
        if self.stats is None:
            raise RuntimeError("Standardizer 未拟合：必须先 fit(训练折) 再 transform")
        return {k: (row[k] - self.stats[k]["mean"]) / self.stats[k]["std"] for k in self.keys}
