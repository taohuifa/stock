# -*- coding: utf-8 -*-
"""定位 change_pct 与 last 反算偏差最大的日期，判断是除权、拆股还是数据错位。"""
import io, os

D = r"J:\temp\stock\training\models\shared-inputs\kline"


def load(code):
    p = os.path.join(D, code + "_nofq.md")
    rows = []
    with io.open(p, encoding="utf-8") as f:
        for ln in f:
            ln = ln.strip()
            if not ln.startswith("|") or ln.startswith("| ---") or ln.startswith("| date"):
                continue
            c = [x.strip() for x in ln.strip("|").split("|")]
            if len(c) < 9:
                continue
            try:
                rows.append(dict(date=c[0], open=float(c[1]), last=float(c[2]),
                                 high=float(c[3]), low=float(c[4]),
                                 volume=float(c[5]), amount=float(c[6]),
                                 exchange=float(c[7]) if c[7] else 0.0,
                                 chg=float(c[8])))
            except ValueError:
                continue
    rows.sort(key=lambda r: r["date"])
    return rows


for code, name in [("usNVDA", "英伟达"), ("usGOOGL", "谷歌-A"), ("hk00700", "腾讯控股"), ("hk00005", "汇丰控股")]:
    r = load(code)
    bad = []
    for i in range(1, len(r)):
        if r[i - 1]["last"] <= 0:
            continue
        calc = (r[i]["last"] / r[i - 1]["last"] - 1) * 100
        d = calc - r[i]["chg"]
        if abs(d) >= 0.02:
            bad.append((abs(d), r[i]["date"], r[i - 1]["last"], r[i]["last"], calc, r[i]["chg"], d))
    bad.sort(reverse=True)
    print("=" * 100)
    print("%s  偏差 >=0.02pct 共 %d 条 / %d 条" % (name, len(bad), len(r) - 1))
    print("%-12s %10s %10s %10s %10s %10s" % ("date", "prev_last", "last", "calc%", "chg%", "diff"))
    for _, dt, pl, cl, calc, chg, d in bad[:12]:
        print("%-12s %10.3f %10.3f %10.3f %10.3f %10.3f" % (dt, pl, cl, calc, chg, d))
    if bad:
        ds = sorted(x[1] for x in bad)
        print("  偏差日期范围: %s ~ %s" % (ds[0], ds[-1]))
