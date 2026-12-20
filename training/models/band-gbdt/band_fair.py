# -*- coding: utf-8 -*-
"""公平比较：所有方案限制在同一标的集合、同一 t 区间；HAR 的区间倍数改为滚动估计（去前视）。"""
import io, os, math

D = r"J:\temp\stock\training\models\shared-inputs\kline"
CODES = [("hk00700", "腾讯控股"), ("hk00005", "汇丰控股"), ("hk01810", "小米集团-W"),
         ("hk00100", "MINIMAX-W"), ("usNVDA", "英伟达"), ("usGOOGL", "谷歌-A")]
T0 = 300          # 所有方案统一起点
HAR_W = 250       # HAR 滚动 OLS 窗口
NOM = 0.80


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
                rows.append(dict(date=c[0], chg=float(c[8])))
            except ValueError:
                continue
    rows.sort(key=lambda r: r["date"])
    return rows


def quantile(sx, q):
    n = len(sx)
    if n == 0:
        return float("nan")
    pos = q * (n - 1)
    lo = int(math.floor(pos))
    hi = min(lo + 1, n - 1)
    f = pos - lo
    return sx[lo] * (1 - f) + sx[hi] * f


def mean(xs):
    return sum(xs) / len(xs) if xs else float("nan")


def pinball(y, qh, a):
    d = y - qh
    return a * d if d >= 0 else (a - 1) * d


def ols_beta(X, y):
    n, k = len(y), len(X) + 1
    if n <= k + 3:
        return None
    A = [[1.0] + [X[j][i] for j in range(len(X))] for i in range(n)]
    AtA = [[sum(A[i][p] * A[i][q] for i in range(n)) for q in range(k)] for p in range(k)]
    Aty = [sum(A[i][p] * y[i] for i in range(n)) for p in range(k)]
    M = [AtA[p][:] + [Aty[p]] for p in range(k)]
    for c in range(k):
        piv = max(range(c, k), key=lambda r: abs(M[r][c]))
        if abs(M[piv][c]) < 1e-12:
            return None
        M[c], M[piv] = M[piv], M[c]
        for r in range(k):
            if r == c:
                continue
            f = M[r][c] / M[c][c]
            for q in range(c, k + 1):
                M[r][q] -= f * M[c][q]
    return [M[p][k] / M[p][p] for p in range(k)]


def ev(ys, lo, hi):
    n = len(ys)
    cov = mean([1.0 if lo[i] <= ys[i] <= hi[i] else 0.0 for i in range(n)])
    wid = mean([hi[i] - lo[i] for i in range(n)])
    pb = mean([pinball(ys[i], lo[i], 0.10) + pinball(ys[i], hi[i], 0.90) for i in range(n)]) / 2
    return cov, wid, pb


def run(code, name):
    rows = load(code)
    if not rows or len(rows) < T0 + 60:
        return None
    rr = [r["chg"] for r in rows[1:]]
    n = len(rr)
    res = {}
    ys = rr[T0:n]

    # A1 / A2 滚动分位
    for tag, W in [("A1 滚动60日分位", 60), ("A2 滚动120日分位", 120)]:
        lo, hi = [], []
        for t in range(T0, n):
            win = sorted(rr[t - W:t])
            lo.append(quantile(win, 0.10))
            hi.append(quantile(win, 0.90))
        res[tag] = ev(ys, lo, hi)

    # C EWMA
    lam, var = 0.94, None
    lo, hi = [], []
    for t in range(T0, n):
        if var is None:
            var = sum(x * x for x in rr[t - 60:t]) / 60.0
        else:
            var = lam * var + (1 - lam) * (rr[t - 1] ** 2)
        sd = math.sqrt(var)
        lo.append(-1.2816 * sd)
        hi.append(1.2816 * sd)
    res["C  EWMA(0.94)正态80%"] = ev(ys, lo, hi)

    # B HAR 简化 + 滚动估计区间倍数（去前视）
    def FEAT(t):
        return [abs(rr[t]), mean([abs(x) for x in rr[t - 4:t + 1]]),
                mean([abs(x) for x in rr[t - 21:t + 1]])]

    lo, hi, ys2 = [], [], []
    for t in range(T0, n):
        Xs, Ys = [], []
        for s in range(t - HAR_W, t):
            Xs.append(FEAT(s))
            Ys.append(abs(rr[s + 1]))
        cols = [list(c) for c in zip(*Xs)]
        beta = ols_beta(cols, Ys)
        if not beta:
            continue
        f = FEAT(t - 1)
        pa = max(beta[0] + sum(beta[j + 1] * f[j] for j in range(3)), 1e-6)
        # 倍数：过去 250 日 |r| / 同期 HAR 预测 |r| 的 90/10 分位，滚动估计
        ratios = []
        for s in range(t - HAR_W, t):
            bb = ols_beta([list(c) for c in zip(*[FEAT(u) for u in range(s - HAR_W, s)])],
                          [abs(rr[u + 1]) for u in range(s - HAR_W, s)]) if s - HAR_W >= 0 else None
            if not bb:
                continue
            ff = FEAT(s - 1)
            pp = max(bb[0] + sum(bb[j + 1] * ff[j] for j in range(3)), 1e-6)
            ratios.append(rr[s] / pp)
        if len(ratios) < 100:
            continue
        rs = sorted(ratios)
        lo.append(pa * quantile(rs, 0.10))
        hi.append(pa * quantile(rs, 0.90))
        ys2.append(rr[t])
    if len(ys2) > 50:
        res["B  HAR+滚动倍数"] = ev(ys2, lo, hi)
        res["_nB"] = len(ys2)

    # 现行固定 ±1.0%
    res["现行 固定±1.0%"] = ev(ys, [-1.0] * len(ys), [1.0] * len(ys))
    res["_n"] = len(ys)
    return name, n, res


print("=" * 116)
print("公平比较：统一 t>=%d、统一标的集合；HAR 区间倍数改为滚动估计（无前视）" % T0)
print("=" * 116)
print("%-12s %6s  %-24s %8s %8s %10s" % ("标的", "n", "方案", "覆盖率", "宽度pct", "pinball"))
allr = []
for code, name in CODES:
    r = run(code, name)
    if not r:
        print("%-12s 样本不足（n<%d），跳过" % (name, T0 + 60))
        continue
    nm, n, res = r
    allr.append((nm, n, res))
    for k in ["现行 固定±1.0%", "A1 滚动60日分位", "A2 滚动120日分位",
              "C  EWMA(0.94)正态80%", "B  HAR+滚动倍数"]:
        if k not in res:
            continue
        cov, wid, pb = res[k]
        print("%-12s %6d  %-24s %7.1f%% %8.3f %10.4f" % (nm, n, k, cov * 100, wid, pb))
    print("-" * 116)

print()
print("=" * 116)
print("汇总（仅统计 5 只方案齐全的标的）")
print("=" * 116)
keys = ["现行 固定±1.0%", "A1 滚动60日分位", "A2 滚动120日分位",
        "C  EWMA(0.94)正态80%", "B  HAR+滚动倍数"]
full = [(nm, n, res) for nm, n, res in allr if all(k in res for k in keys)]
print("齐全标的：", ", ".join(nm for nm, _, _ in full))
print("%-24s %10s %10s %12s %14s %10s" % ("方案", "平均覆盖", "偏差pct", "平均宽度", "平均pinball", "宽度相对A2"))
base = None
for k in keys:
    cs = [res[k][0] for _, _, res in full]
    ws = [res[k][1] for _, _, res in full]
    ps = [res[k][2] for _, _, res in full]
    if k == "A2 滚动120日分位":
        base = mean(ws)
    print("%-24s %9.1f%% %10.1f %12.3f %14.4f" % (k, mean(cs) * 100, (mean(cs) - NOM) * 100,
                                                   mean(ws), mean(ps)))
if base:
    print()
    print("相对 A2 的宽度比 / pinball 比：")
    for k in keys:
        ws = [res[k][1] for _, _, res in full]
        ps = [res[k][2] for _, _, res in full]
        print("  %-24s 宽度 %5.2fx   pinball %5.2fx" % (k, mean(ws) / base,
                                                       mean(ps) / mean([res["A2 滚动120日分位"][2] for _, _, res in full])))
