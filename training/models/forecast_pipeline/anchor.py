# -*- coding: utf-8 -*-
"""价值锚：回答「当前股价合不合理」的水平量。

与预测模型完全隔离：这里不预测未来，也不使用任何预测特征。
  range_anchor    : 历史价格区间 + 位置分位（无参数，可立即使用）
  valuation_anchor: 估值分位（需要 point-in-time 估值序列；缺数据即降级为 None）

缺数据时一律返回 None，由合成层输出「无估值锚，无法判断合理性」。
"""
from __future__ import annotations


def range_anchor(bars, price, window=250):
    """历史价格区间锚：过去 window 根日线的最高/最低与当前价位置分位。"""
    if not bars or len(bars) < window:
        return None
    recent = bars[-window:]
    hi = max(b.get("high", b["close"]) for b in recent)
    lo = min(b.get("low", b["close"]) for b in recent)
    pct = (price - lo) / (hi - lo) if hi > lo else 0.5
    return {
        "price": price,
        "low": lo,
        "high": hi,
        "pct": pct,
        "window": window,
        "source": "历史价格区间",
    }


def valuation_anchor(series, price, key="pe_ttm"):
    """估值分位锚：需要按日期升序的 point-in-time 估值序列。

    series 缺失或为空时返回 None（不猜测、不用其他口径凑数）。
    """
    if not series:
        return None
    vals = [float(s[key]) for s in series if s.get(key) is not None]
    if len(vals) < 2:
        return None
    cur = vals[-1]
    below = sum(1 for v in vals if v <= cur)
    return {
        "price": price,
        "low": min(vals),
        "high": max(vals),
        "pct": below / float(len(vals)),
        "source": "估值分位（%s，%d 期）" % (key, len(vals)),
    }
