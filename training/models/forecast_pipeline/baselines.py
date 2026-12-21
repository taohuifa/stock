# -*- coding: utf-8 -*-
"""基准套件：事前基准 + 显著性检验。

纪律：
  - 所有基准必须事前可知（只用决策时点已实现的信息）
  - 历史均值只用「标签窗口已结束」的样本，避免前视
  - 事后基准（如按目标日实况多数类猜）一律硬拒绝
"""
from __future__ import annotations

import math


def return_baselines(rows):
    """收益类事前基准，返回与 rows 对齐的预测列表。

    zero      : 预测 0（无信息）
    hist_mean : 已实现标签的扩张均值（只用 label_end_idx <= 当前 i 的样本）
    """
    zero = [0.0 for _ in rows]
    hist = []
    realized = []          # 已实现标签队列
    ptr = 0                # rows 中已可判定为「已实现」的前缀指针
    for row in rows:
        while ptr < len(rows) and rows[ptr]["label_end_idx"] <= row["i"]:
            realized.append(rows[ptr]["y"])
            ptr += 1
        hist.append(sum(realized) / float(len(realized)) if realized else 0.0)
    return {"zero": zero, "hist_mean": hist}


def direction_baselines(rows):
    """方向类事前基准，返回与 rows 对齐的 +1 / -1 预测。"""
    return {
        "always_up": [1 for _ in rows],
        "always_down": [-1 for _ in rows],
        "momentum": [1 if row["r1"] > 0 else -1 for row in rows],
    }


def ex_post_majority(rows):
    """事后基准（按目标日实况多数类猜）：一律硬拒绝。

    这类基准用结果反推预测，不可交易；用它评估会把真信号压成 0。
    """
    raise ValueError("事后基准被禁用：按实况多数类猜不可交易，会把真信号压成 0")


def _norm_sf(z):
    """标准正态右尾概率。"""
    return 0.5 * (1.0 - math.erf(z / math.sqrt(2.0)))


def dm_test(err_model, err_base, horizon=1):
    """Diebold-Mariano 检验。

    err_*: 逐样本损失序列（长度必须一致）。
    返回 (stat, p)：stat > 0 表示模型损失更低；p 为双侧 p 值。
    方差按 Newey-West 风格做 horizon 阶自相关修正。
    """
    n = len(err_model)
    if n != len(err_base):
        raise ValueError("损失序列长度不一致")
    if n < 2:
        return 0.0, 1.0

    d = [b - a for a, b in zip(err_model, err_base)]
    mean_d = sum(d) / float(n)
    gamma0 = sum((x - mean_d) ** 2 for x in d) / float(n)
    var = gamma0
    for k in range(1, max(1, horizon)):
        cov = sum((d[t] - mean_d) * (d[t - k] - mean_d) for t in range(k, n)) / float(n)
        var += 2.0 * (1.0 - k / float(horizon)) * cov
    var = var / float(n)
    if var <= 0:
        return 0.0, 1.0
    stat = mean_d / math.sqrt(var)
    p = min(1.0, 2.0 * _norm_sf(abs(stat)))
    return stat, p


def holm_bonferroni(pvals):
    """Holm-Bonferroni 逐步校正，返回与输入同序的调整后 p 值。"""
    m = len(pvals)
    order = sorted(range(m), key=lambda k: pvals[k])
    adj_sorted = []
    prev = 0.0
    for rank, k in enumerate(order):
        val = min(1.0, (m - rank) * pvals[k])
        prev = max(prev, val)
        adj_sorted.append(prev)
    out = [0.0] * m
    for rank, k in enumerate(order):
        out[k] = adj_sorted[rank]
    return out


def mcnemar_exact(b, c):
    """McNemar 精确配对检验（双侧）。

    b = 基准对·模型错；c = 基准错·模型对。
    """
    n = b + c
    if n == 0:
        return 1.0
    tail = sum(math.comb(n, i) for i in range(0, min(b, c) + 1))
    return min(1.0, 2.0 * tail / float(2 ** n))
