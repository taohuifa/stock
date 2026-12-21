# -*- coding: utf-8 -*-
"""影子台账：记录每期两行结论与事后实际，产出校准与实现值诊断。

纪律：
  - 追加按 (date, code, horizon) 幂等，同一期重复运行不产生重复行
  - 事后回填只写派生字段（实际收益 / 是否覆盖 / 是否触发失效），不改原输出
  - 写入走原子替换
"""
from __future__ import annotations

import csv
import os

FIELDS = [
    "date", "code", "horizon", "conclusion", "mean", "sigma",
    "net_advantage", "threshold", "failure_level", "failure_source",
    "p10", "p90",
    "actual", "covered", "triggered",
]

KEY = ("date", "code", "horizon")
DERIVED = ("actual", "covered", "triggered")


class Ledger(object):
    def __init__(self, path):
        self.path = path

    # ---- 读 ----
    def rows(self):
        if not os.path.exists(self.path):
            return []
        with open(self.path, newline="", encoding="utf-8") as f:
            return [dict(r) for r in csv.DictReader(f)]

    def _key(self, row):
        return tuple(str(row[k]) for k in KEY)

    # ---- 写 ----
    def _write(self, rows):
        tmp = self.path + ".tmp"
        with open(tmp, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=FIELDS)
            w.writeheader()
            for r in rows:
                w.writerow({k: r.get(k, "") for k in FIELDS})
        os.replace(tmp, self.path)

    def append(self, record):
        """追加一条结论；同键已存在则不写并返回 False。"""
        rows = self.rows()
        key = self._key(record)
        if any(self._key(r) == key for r in rows):
            return False
        row = {k: record.get(k, "") for k in FIELDS}
        for k in DERIVED:
            row.setdefault(k, "")
        rows.append(row)
        self._write(rows)
        return True

    def backfill(self, key_record, actual, covered, triggered):
        """回填派生字段；原输出字段一律不改。找不到该键时返回 False。"""
        rows = self.rows()
        key = self._key(key_record)
        hit = None
        for r in rows:
            if self._key(r) == key:
                hit = r
                break
        if hit is None:
            return False
        for k in FIELDS:
            if k in DERIVED:
                continue
            if k in key_record and str(hit.get(k, "")) != str(key_record[k]):
                raise ValueError("回填不得修改原输出字段 %s" % k)
        hit["actual"] = actual
        hit["covered"] = covered
        hit["triggered"] = triggered
        self._write(rows)
        return True

    # ---- 诊断 ----
    def diagnostics(self):
        """覆盖率与优势比实现值（只用已回填行）。"""
        rows = self.rows()
        filled = [r for r in rows if str(r.get("actual", "")).strip() != ""]
        out = {"n_total": len(rows), "n_backfilled": len(filled),
               "coverage": None, "realized_advantage": None}
        if not filled:
            return out
        cov = [float(r["covered"]) for r in filled if str(r.get("covered", "")).strip() != ""]
        if cov:
            out["coverage"] = sum(cov) / float(len(cov))
        actuals = [float(r["actual"]) for r in filled]
        if len(actuals) > 1:
            m = sum(actuals) / float(len(actuals))
            sd = (sum((x - m) ** 2 for x in actuals) / float(len(actuals) - 1)) ** 0.5
            if sd > 0:
                out["realized_advantage"] = m / sd
        return out
