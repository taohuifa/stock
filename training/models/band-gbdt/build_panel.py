# -*- coding: utf-8 -*-
"""构建日频训练面板 panel_daily.csv（M0 阶段）。

单元 = (code, date)。标签 y = 次日 change_pct。
特征全部只用 t 及之前的数据（无前视）。
纪律：
  - 标签与特征收益率一律用接口 change_pct；用 last 反算做一致性校验，偏离 >=0.02pct 整条剔除。
  - 面板落本模型目录 panel_daily.csv（training/models/band-gbdt/），与 raw_inputs.csv 事实源隔离。
  - 不含南向（无区间接口）、不含卖空（2022 段日期错位未校验）、不含基准（第一版）。
"""
import io, os, csv, math

HERE = os.path.dirname(os.path.abspath(__file__))
TMP = r"J:\temp\stock\training\models\shared-inputs\kline"
OUT = os.path.join(HERE, "panel_daily.csv")
TOL = 0.02

TARGETS = [
    ("hk02513", "智谱", "hk"),
    ("hk00100", "MINIMAX-W", "hk"),
    ("hk01810", "小米集团-W", "hk"),
    ("hk00700", "腾讯控股", "hk"),
    ("hk00005", "汇丰控股", "bank"),
    ("usNVDA", "英伟达", "us"),
    ("usGOOGL", "谷歌-A", "us"),
]

FIELDS = ["code", "name", "kind", "date", "turnover",
          "r1", "r2", "r3", "r4", "r5",
          "absr_5", "absr_10", "absr_20", "absr_60",
          "std_5", "std_20",
          "har_d", "har_w", "har_m",
          "ma_dev_5", "ma_dev_20", "ma_dev_60",
          "pos_20", "amp", "vol_ratio_20",
          "y"]


def load_cli(code):
    p = os.path.join(TMP, code + "_nofq.md")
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
                rows.append(dict(date=c[0], open=float(c[1]), close=float(c[2]),
                                 high=float(c[3]), low=float(c[4]),
                                 volume=float(c[5]), amount=float(c[6]),
                                 turnover=float(c[7]) if c[7] else 0.0,
                                 chg=float(c[8])))
            except ValueError:
                continue
    rows.sort(key=lambda r: r["date"])
    return rows


def mean(xs):
    return sum(xs) / len(xs) if xs else float("nan")


def std(xs):
    n = len(xs)
    if n < 2:
        return float("nan")
    m = mean(xs)
    return math.sqrt(sum((x - m) ** 2 for x in xs) / (n - 1))


def build_one(code, name, kind):
    rows = load_cli(code)
    if len(rows) < 150:
        return [], 0, "样本不足"

    # 一致性校验 + 剔除
    keep, dropped = [], 0
    for i in range(1, len(rows)):
        if rows[i - 1]["close"] <= 0:
            dropped += 1
            continue
        calc = (rows[i]["close"] / rows[i - 1]["close"] - 1) * 100
        if abs(calc - rows[i]["chg"]) >= TOL:
            dropped += 1
            continue
        keep.append(rows[i])

    n = len(keep)
    out = []
    for i in range(n):
        # 标签：次日 change_pct（最后一条无标签）
        if i + 1 >= n:
            break
        y = keep[i + 1]["chg"]
        r = keep[i]["chg"]

        def lag(k):
            j = i - k
            return keep[j]["chg"] if j >= 0 else float("nan")

        def win_mean(arr, w, fn=lambda x: x):
            j0 = i - w + 1
            if j0 < 0:
                return float("nan")
            return mean([fn(arr[j]) for j in range(j0, i + 1)])

        chgs = [x["chg"] for x in keep]
        closes = [x["close"] for x in keep]
        vols = [x["volume"] for x in keep]

        absr_5 = win_mean(chgs, 5, abs)
        absr_10 = win_mean(chgs, 10, abs)
        absr_20 = win_mean(chgs, 20, abs)
        absr_60 = win_mean(chgs, 60, abs)

        def win_std(w):
            j0 = i - w + 1
            if j0 < 0:
                return float("nan")
            return std([chgs[j] for j in range(j0, i + 1)])

        def ma_dev(w):
            j0 = i - w + 1
            if j0 < 0:
                return float("nan")
            ma = mean([closes[j] for j in range(j0, i + 1)])
            return (closes[i] / ma - 1) * 100 if ma else float("nan")

        def pos(w):
            j0 = i - w + 1
            if j0 < 0:
                return float("nan")
            seg = closes[j0:i + 1]
            lo, hi = min(seg), max(seg)
            return (closes[i] - lo) / (hi - lo) if hi > lo else 0.5

        def vol_ratio(w):
            j0 = i - w + 1
            if j0 < 0:
                return float("nan")
            mv = mean([vols[j] for j in range(j0, i + 1)])
            return vols[i] / mv if mv else float("nan")

        rec = dict(code=code, name=name, kind=kind, date=keep[i]["date"],
                   turnover=keep[i]["turnover"],
                   r1=r, r2=lag(1), r3=lag(2), r4=lag(3), r5=lag(4),
                   absr_5=absr_5, absr_10=absr_10, absr_20=absr_20, absr_60=absr_60,
                   std_5=win_std(5), std_20=win_std(20),
                   har_d=abs(r), har_w=win_mean(chgs, 5, abs), har_m=win_mean(chgs, 22, abs),
                   ma_dev_5=ma_dev(5), ma_dev_20=ma_dev(20), ma_dev_60=ma_dev(60),
                   pos_20=pos(20),
                   amp=(keep[i]["high"] - keep[i]["low"]) / keep[i]["close"] * 100
                       if keep[i]["close"] else float("nan"),
                   vol_ratio_20=vol_ratio(20),
                   y=y)
        out.append(rec)
    return out, dropped, "ok"


def main():
    allrows = []
    print("%-14s %8s %8s %10s %10s" % ("标的", "原始行", "剔除", "面板行", "起止"))
    for code, name, kind in TARGETS:
        rows, dropped, msg = build_one(code, name, kind)
        if not rows:
            print("%-14s %s" % (name, msg))
            continue
        allrows.extend(rows)
        print("%-14s %8d %8d %10d  %s ~ %s" % (
            name, len(load_cli(code)), dropped, len(rows), rows[0]["date"], rows[-1]["date"]))

    # 剔除含 NaN 的行（特征窗口不足）
    feat = [f for f in FIELDS if f not in ("code", "name", "kind", "date", "y")]
    clean = []
    nan_drop = 0
    for r in allrows:
        bad = False
        for f in feat + ["y"]:
            v = r.get(f)
            if v is None or (isinstance(v, float) and (math.isnan(v) or math.isinf(v))):
                bad = True
                break
        if bad:
            nan_drop += 1
        else:
            clean.append(r)

    clean.sort(key=lambda r: (r["date"], r["code"]))
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with io.open(OUT, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        for r in clean:
            w.writerow({k: ("%.6f" % r[k] if isinstance(r[k], float) else r[k]) for k in FIELDS})

    print()
    print("面板行数 %d（NaN 剔除 %d）" % (len(clean), nan_drop))
    print("日期范围 %s ~ %s" % (clean[0]["date"], clean[-1]["date"]))
    dates = sorted(set(r["date"] for r in clean))
    print("全局交易日数 %d" % len(dates))
    print("特征数 %d：%s" % (len(feat), ", ".join(feat)))
    print("已写入", OUT)


if __name__ == "__main__":
    main()
