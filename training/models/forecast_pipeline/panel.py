# -*- coding: utf-8 -*-
"""面板构建器：逐日一行 + 未来 T 日价格收益率标签 + 数据质量报告。

只做「把原始日线变成可训练面板」这一件事；口径与纪律集中在这一处：
  - 标签 = 未来 T 个交易日 change_pct 的复合收益（价格收益，不含股息）
  - change_pct 与收盘价比值偏离超容差的日期整根剔除，并记入质量报告
  - 每行带标签窗口（起止日期与下标），供切分器做 purge
"""
from __future__ import annotations

DEFAULT_TOL_PCT = 0.02


class Panel(object):
    """面板产物：rows 为逐日字典列表，quality 为数据质量报告。"""

    def __init__(self, rows, quality):
        self.rows = rows
        self.quality = quality


def _implied_change(bars, i):
    """由收盘价比值反算的涨跌幅（pct）。"""
    return (bars[i]["close"] / bars[i - 1]["close"] - 1.0) * 100.0


def _validate(bars, tol_pct):
    """剔除口径不一致的日线；返回 (存活列表, 剔除记录)。"""
    kept, dropped = [], []
    for i, bar in enumerate(bars):
        if i > 0:
            diff = abs(bar["change_pct"] - _implied_change(bars, i))
            if diff >= tol_pct:
                dropped.append({
                    "date": bar["date"],
                    "reason": "change_pct 与收盘价比值不一致（差 %.4f pct，疑似拆股/除净）" % diff,
                })
                continue
        kept.append(bar)
    return kept, dropped


def _forward_return(bars, i, horizon):
    """未来 horizon 个交易日 change_pct 的复合收益（pct）。"""
    acc = 1.0
    for k in range(1, horizon + 1):
        acc *= (1.0 + bars[i + k]["change_pct"] / 100.0)
    return (acc - 1.0) * 100.0


def _mean(xs):
    return sum(xs) / float(len(xs))


def _std(xs):
    m = _mean(xs)
    return (sum((x - m) ** 2 for x in xs) / float(len(xs) - 1)) ** 0.5


def _features(bars, j):
    """只用 j 及之前的日线计算特征（无前视）。"""
    chg = [bars[k]["change_pct"] for k in range(j + 1)]
    close = [bars[k]["close"] for k in range(j + 1)]
    high = [bars[k].get("high", bars[k]["close"]) for k in range(j + 1)]
    low = [bars[k].get("low", bars[k]["close"]) for k in range(j + 1)]
    absr = [abs(x) for x in chg]

    feat = {}
    for lag in range(1, 6):
        feat["r%d" % lag] = chg[j - lag + 1]
    for win in (5, 10, 20, 60):
        feat["absr_%d" % win] = _mean(absr[j - win + 1:j + 1])
    feat["std_5"] = _std(chg[j - 4:j + 1])
    feat["std_20"] = _std(chg[j - 19:j + 1])
    feat["har_d"] = absr[j]
    feat["har_w"] = feat["absr_5"]
    feat["har_m"] = _mean(absr[j - 21:j + 1])
    for win in (5, 20, 60):
        feat["ma_dev_%d" % win] = (close[j] / _mean(close[j - win + 1:j + 1]) - 1.0) * 100.0
    hi = max(high[j - 19:j + 1])
    lo = min(low[j - 19:j + 1])
    feat["pos_20"] = (close[j] - lo) / (hi - lo) if hi > lo else 0.5
    feat["amp"] = (high[j] - low[j]) / close[j] * 100.0
    return feat


def build_panel(bars, horizon=20, min_history=60, tol_pct=DEFAULT_TOL_PCT):
    """构建逐日面板。

    bars: 按日期升序的日线字典列表，至少含 date / close / change_pct。
    horizon: 标签时间窗 T（交易日）。
    min_history: 特征所需的最少历史根数（须 ≥ 60）。
    tol_pct: change_pct 与收盘价比值的一致性容差（pct）。
    """
    kept, dropped = _validate(bars, tol_pct)

    rows = []
    for j in range(min_history, len(kept) - horizon):
        row = {
            "i": j,
            "date": kept[j]["date"],
            "close": kept[j]["close"],
            "y": _forward_return(kept, j, horizon),
            "label_start": kept[j + 1]["date"],
            "label_end": kept[j + horizon]["date"],
            "label_start_idx": j + 1,
            "label_end_idx": j + horizon,
        }
        row.update(_features(kept, j))
        rows.append(row)

    quality = {
        "n_bars": len(bars),
        "n_kept": len(kept),
        "n_rows": len(rows),
        "horizon": horizon,
        "min_history": min_history,
        "tol_pct": tol_pct,
        "dropped": dropped,
    }
    return Panel(rows, quality)


def live_row(bars, min_history=60, tol_pct=DEFAULT_TOL_PCT):
    """最新一根日线的「当期行」：有特征、无标签。

    面板 rows 的最后一行是「最后一个标签已结束」的样本，比最新日线早 T 个交易日；
    当期预测必须用最新日线的特征，否则预测与现价会错开一个时间窗。
    """
    kept, _ = _validate(bars, tol_pct)
    j = len(kept) - 1
    if j < min_history:
        return None
    row = {
        "i": j,
        "date": kept[j]["date"],
        "close": kept[j]["close"],
        "y": None,
        "label_start": None,
        "label_end": None,
        "label_start_idx": None,
        "label_end_idx": None,
    }
    row.update(_features(kept, j))
    return row
