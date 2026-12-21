# -*- coding: utf-8 -*-
"""装载器：把项目既有的日 K 文本缓存解析为标准 bars。

只读，不写回任何数据源。
"""
from __future__ import annotations

import io


def parse_kline_md(text):
    """解析竖线表格格式的日 K 文本，返回按日期升序的 bars。

    列序：date | open | last | high | low | volume | amount | exchange | chg
    """
    bars = []
    for line in text.splitlines():
        line = line.strip()
        if not line.startswith("|"):
            continue
        if line.startswith("| ---") or line.startswith("| date"):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if len(cells) < 9:
            continue
        try:
            bars.append({
                "date": cells[0],
                "open": float(cells[1]),
                "close": float(cells[2]),
                "high": float(cells[3]),
                "low": float(cells[4]),
                "volume": float(cells[5]) if cells[5] else 0.0,
                "amount": float(cells[6]) if cells[6] else 0.0,
                "turnover": float(cells[7]) if cells[7] else 0.0,
                "change_pct": float(cells[8]),
            })
        except ValueError:
            continue
    bars.sort(key=lambda b: b["date"])
    return bars


def load_kline_md(path):
    """从文件读取并解析（只读）。"""
    with io.open(path, encoding="utf-8") as f:
        return parse_kline_md(f.read())
