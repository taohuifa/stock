# -*- coding: utf-8 -*-
"""次日涨幅（收益率）可预测性实测。
只读 training/models/shared-inputs/kline/*.md（westock CLI kline --fq nofq），不改任何模型与交付物。
"""
import io, os, math, json

D = r"J:\temp\stock\training\models\shared-inputs\kline"
CODES = [("hk00700", "腾讯控股"), ("hk00005", "汇丰控股"), ("hk01810", "小米集团-W"),
         ("hk00100", "MINIMAX-W"), ("usNVDA", "英伟达"), ("usGOOGL", "谷歌-A")]


def load(code):
    p = os.path.join(D, code + "_nofq.md")
    if not os.path.exists(p):
        return None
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


def pct(a, b):
    return 100.0 * a / b if b else float("nan")


def mean(xs):
    return sum(xs) / len(xs) if xs else float("nan")


def sd(xs):
    if len(xs) < 2:
        return float("nan")
    m = mean(xs)
    return math.sqrt(sum((x - m) ** 2 for x in xs) / (len(xs) - 1))


def corr(a, b):
    n = len(a)
    if n < 3:
        return float("nan")
    ma, mb = mean(a), mean(b)
    sa = math.sqrt(sum((x - ma) ** 2 for x in a))
    sb = math.sqrt(sum((x - mb) ** 2 for x in b))
    if sa == 0 or sb == 0:
        return float("nan")
    return sum((a[i] - ma) * (b[i] - mb) for i in range(n)) / (sa * sb)


def ols_r2(y, X):
    """y ~ [1] + X；返回 R2 与系数（正规方程，小维度）。"""
    n = len(y)
    k = len(X) + 1
    if n <= k + 2:
        return float("nan"), []
    A = [[1.0] + [X[j][i] for j in range(len(X))] for i in range(n)]
    AtA = [[sum(A[i][p] * A[i][q] for i in range(n)) for q in range(k)] for p in range(k)]
    Aty = [sum(A[i][p] * y[i] for i in range(n)) for p in range(k)]
    # 高斯消元
    M = [AtA[p][:] + [Aty[p]] for p in range(k)]
    for c in range(k):
        piv = max(range(c, k), key=lambda r: abs(M[r][c]))
        if abs(M[piv][c]) < 1e-12:
            return float("nan"), []
        M[c], M[piv] = M[piv], M[c]
        for r in range(k):
            if r == c:
                continue
            f = M[r][c] / M[c][c]
            for q in range(c, k + 1):
                M[r][q] -= f * M[c][q]
    beta = [M[p][k] / M[p][p] for p in range(k)]
    yhat = [sum(A[i][p] * beta[p] for p in range(k)) for i in range(n)]
    my = mean(y)
    sst = sum((y[i] - my) ** 2 for i in range(n))
    sse = sum((y[i] - yhat[i]) ** 2 for i in range(n))
    return (1 - sse / sst if sst else float("nan")), beta


def mae(pred, y):
    return mean([abs(pred[i] - y[i]) for i in range(len(y))])


def rmse(pred, y):
    return math.sqrt(mean([(pred[i] - y[i]) ** 2 for i in range(len(y))]))


def diracc(pred, y):
    return mean([1.0 if (pred[i] > 0) == (y[i] > 0) else 0.0 for i in range(len(y))])


out = {}
print("=" * 108)
print("A. 标签一致性：接口 change_pct vs 由 last 反算的相邻日比值（nofq）")
print("=" * 108)
print("%-14s %7s %10s %12s %12s %10s" % ("标的", "行数", "起", "止", "一致率", "最大偏差pct"))
for code, name in CODES:
    r = load(code)
    if not r:
        print("%-14s 缺失" % name)
        continue
    ok = bad = 0
    mx = 0.0
    for i in range(1, len(r)):
        if r[i - 1]["last"] <= 0:
            continue
        calc = (r[i]["last"] / r[i - 1]["last"] - 1) * 100
        d = abs(calc - r[i]["chg"])
        if d < 0.02:
            ok += 1
        else:
            bad += 1
        mx = max(mx, d)
    print("%-14s %7d %10s %12s %11.1f%% %10.3f" % (
        name, len(r), r[0]["date"], r[-1]["date"], pct(ok, ok + bad), mx))
    out[code] = dict(n=len(r), start=r[0]["date"], end=r[-1]["date"],
                     chg_ok=pct(ok, ok + bad), chg_maxdiff=mx)

print()
print("=" * 108)
print("B. 次日涨幅 r(t+1) 的分布与零基准（单位 pct；r = 接口 change_pct，已含拆股/除净调整）")
print("=" * 108)
print("%-14s %6s %8s %8s %8s %8s %8s %9s %9s" % (
    "标的", "n", "均值", "标准差", "MAE0", "RMSE0", "|r|<1%", "P10", "P90"))
for code, name in CODES:
    r = load(code)
    if not r or len(r) < 30:
        continue
    rr = [r[i]["chg"] for i in range(1, len(r))]
    srt = sorted(rr)
    p10 = srt[int(0.10 * len(srt))]
    p90 = srt[int(0.90 * len(srt))]
    within = mean([1.0 if abs(x) < 1.0 else 0.0 for x in rr])
    print("%-14s %6d %8.3f %8.3f %8.3f %8.3f %7.1f%% %9.3f %9.3f" % (
        name, len(rr), mean(rr), sd(rr), mean([abs(x) for x in rr]),
        math.sqrt(mean([x * x for x in rr])), within * 100, p10, p90))

print()
print("=" * 108)
print("C. 可预测性：自相关 + 回归 R² + 方向准确率（r(t+1)=change_pct 为标签，特征只用 t 及之前）")
print("=" * 108)
print("%-14s %7s %7s %7s %7s %8s %8s %8s %8s" % (
    "标的", "AC1", "AC2", "AC5", "R2_1", "R2_5", "猜涨", "猜跌", "动量"))
for code, name in CODES:
    r = load(code)
    if not r or len(r) < 60:
        continue
    rr = [r[i]["chg"] for i in range(1, len(r))]
    n = len(rr)
    ac1 = corr(rr[:-1], rr[1:])
    ac2 = corr(rr[:-2], rr[2:])
    ac5 = corr(rr[:-5], rr[5:])
    # R2_1: r(t+1) ~ r(t)
    y = rr[1:]
    X1 = [rr[:-1]]
    r2_1, _ = ols_r2(y, X1)
    # R2_5: r(t+1) ~ r(t), r(t-1), r(t-2), r(t-3), r(t-4)
    y5 = rr[5:]
    X5 = [rr[4:-1], rr[3:-2], rr[2:-3], rr[1:-4], rr[0:-5]]
    r2_5, _ = ols_r2(y5, X5)
    up = mean([1.0 if x > 0 else 0.0 for x in rr])
    dn = 1 - up
    mom = mean([1.0 if (rr[i] > 0) == (rr[i + 1] > 0) else 0.0 for i in range(n - 1)])
    print("%-14s %7.3f %7.3f %7.3f %8.4f %8.4f %7.1f%% %7.1f%% %7.1f%%" % (
        name, ac1, ac2, ac5, r2_1, r2_5, up * 100, dn * 100, mom * 100))

print()
print("=" * 108)
print("D. 二阶矩对照：|r(t+1)| 与 r(t+1)² 的可预测性（同一样本、同样特征集）")
print("=" * 108)
print("%-14s %10s %10s %10s %10s" % ("标的", "R2(|r|)", "R2(r²)", "AC1(|r|)", "AC5(|r|)"))
for code, name in CODES:
    r = load(code)
    if not r or len(r) < 60:
        continue
    rr = [r[i]["chg"] for i in range(1, len(r))]
    ab = [abs(x) for x in rr]
    sq = [x * x for x in rr]
    r2_ab, _ = ols_r2(ab[5:], [ab[4:-1], ab[3:-2], ab[2:-3], ab[1:-4], ab[0:-5]])
    r2_sq, _ = ols_r2(sq[5:], [sq[4:-1], sq[3:-2], sq[2:-3], sq[1:-4], sq[0:-5]])
    print("%-14s %10.4f %10.4f %10.3f %10.3f" % (
        name, r2_ab, r2_sq, corr(ab[:-1], ab[1:]), corr(ab[:-5], ab[5:])))

print()
print("=" * 108)
print("E. 成本检验：日均 |r| vs 单边 5bp / 10bp 换手成本（决定日频换仓是否可行）")
print("=" * 108)
print("%-14s %10s %12s %12s %12s" % ("标的", "日均|r|pct", "5bp/边净", "10bp/边净", "|r|>10bp占比"))
for code, name in CODES:
    r = load(code)
    if not r or len(r) < 60:
        continue
    rr = [r[i]["chg"] for i in range(1, len(r))]
    a = mean([abs(x) for x in rr])
    big = mean([1.0 if abs(x) > 0.10 else 0.0 for x in rr])
    print("%-14s %10.3f %12.3f %12.3f %11.1f%%" % (name, a, a - 0.10, a - 0.20, big * 100))

print()
print("=" * 108)
print("F. 现有 8 只标的里新股样本量（训练可行性）")
print("=" * 108)
for code, name in CODES:
    r = load(code)
    if not r:
        print("%-14s 缺失（服务限频，未取到）" % name)
        continue
    volok = sum(1 for x in r if x["volume"] > 0)
    print("%-14s %5d 行  %s ~ %s  量价可用 %5d 行" % (name, len(r), r[0]["date"], r[-1]["date"], volok))
