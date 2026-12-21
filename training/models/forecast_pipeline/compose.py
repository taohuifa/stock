# -*- coding: utf-8 -*-
"""合成与降级器：把预测、价值锚、显著性、预登记阈值合成两行结论。

这是诚实性的最后一道闸：
  - 无价值锚 → 价格位置写「无估值锚，无法判断合理性」
  - 无幅度分布 → 优势比不可算 → 只能观望
  - 超额不显著 / 样本不足 / 阈值未登记 → 只能观望
  - 触发失效或事件落在窗口内 → 回避
  - 要给「适合操作」必须能给出失效位及其来源，否则报错而非默认通过
输出永远不含仓位与买卖指令。
"""
from __future__ import annotations

ALPHA = 0.05

WATCH = "观望"
ACT = "适合操作"
AVOID = "回避"


def _price_line(anchor):
    if not anchor:
        return {"status": "no_anchor", "price": None, "low": None, "high": None,
                "pct": None, "source": None,
                "text": "无估值锚，无法判断合理性"}
    return {"status": "ok", "price": anchor["price"], "low": anchor["low"],
            "high": anchor["high"], "pct": anchor["pct"],
            "source": anchor["source"], "text": None}


def _failure_level(pred, anchor, meta):
    """返回 (失效位, 来源)；无法给出时返回 (None, None)。"""
    if pred.get("p10") is not None and anchor:
        price = anchor["price"]
        return price * (1.0 + pred["p10"] / 100.0), "P10"
    src = meta.get("failure_source")
    lvl = meta.get("failure_level")
    if src and lvl is not None:
        return lvl, src
    return None, None


def compose(pred, anchor, significance, threshold, meta):
    """合成两行结论。

    pred: {horizon, basis, mean, sigma, p10, p50, p90}（缺项用 None）
    anchor: {price, low, high, pct, source} 或 None
    significance: {p_value, baseline} 或 None
    threshold: 预登记阈值；未登记传 None
    meta: {n_samples, min_samples, cost, data_completeness, invalidation,
           event_in_window, failure_level?, failure_source?}
    """
    price_line = _price_line(anchor)

    mean = pred.get("mean")
    sigma = pred.get("sigma")
    cost = meta.get("cost") or 0.0

    advantage = None
    net_advantage = None
    if mean is not None and sigma is not None and sigma > 0:
        advantage = mean / sigma
        net_advantage = (mean - cost) / sigma

    reasons = []
    if advantage is None:
        reasons.append("优势比不可算（缺幅度分布）")
    p_value = (significance or {}).get("p_value")
    dm_stat = (significance or {}).get("dm_stat")
    if significance is None or p_value is None:
        reasons.append("无基准对照，不能声称超额")
    else:
        if p_value > ALPHA:
            reasons.append("超额不显著（p=%.4f）" % p_value)
        if dm_stat is None:
            reasons.append("未提供基准比较方向，不能声称超额")
        elif dm_stat <= 0:
            reasons.append("模型未优于基准（DM 统计量 %.2f）" % dm_stat)
    if meta.get("n_samples", 0) < meta.get("min_samples", 0):
        reasons.append("样本量不足（%s < %s）" % (meta.get("n_samples"), meta.get("min_samples")))
    if threshold is None:
        reasons.append("阈值未登记（须预先登记）")

    level, level_src = _failure_level(pred, anchor, meta)

    if meta.get("invalidation") or meta.get("event_in_window"):
        conclusion = AVOID
        reasons.insert(0, "触发失效条件或事件风险落在窗口内")
    elif reasons:
        conclusion = WATCH
    elif net_advantage >= threshold:
        conclusion = ACT
    else:
        conclusion = WATCH
        reasons.append("净优势比 %.3f 低于阈值 %.3f" % (net_advantage, threshold))

    if conclusion == ACT and (level is None or not level_src):
        raise ValueError("要给「适合操作」必须给出失效位及其来源；缺失时不得默认通过")

    action_line = {
        "conclusion": conclusion,
        "mean": mean,
        "sigma": sigma,
        "advantage": advantage,
        "net_advantage": net_advantage,
        "threshold": threshold,
        "failure_level": level,
        "failure_source": level_src,
        "reason": "；".join(reasons) if reasons else "净优势比过阈且无失效因素",
    }

    return {
        "time_window": pred.get("horizon"),
        "basis": pred.get("basis"),
        "price_line": price_line,
        "action_line": action_line,
        "audit": {
            "p10": pred.get("p10"), "p50": pred.get("p50"), "p90": pred.get("p90"),
            "significance": significance,
            "n_samples": meta.get("n_samples"),
            "data_completeness": meta.get("data_completeness"),
            "note": "本卡不含仓位、买卖指令、目标价",
        },
    }
