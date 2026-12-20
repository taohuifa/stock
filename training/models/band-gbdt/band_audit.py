# -*- coding: utf-8 -*-
"""次日涨幅区间的带宽缩放方案对比（walk-forward，只用过去数据）。
方案 A1 滚动 60 日经验分位数 / A2 滚动 120 日 / A3 全样本(对照,含前视) /
     C  EWMA(λ=0.94) 正态 80% / B  HAR 简化(滞后1/5/22 日|r|均值, 滚动 OLS)
评估：覆盖率(名义 80%)、平均区间宽度、pinball loss(α=0.10/0.90)。
标签 = 接口 change_pct。只读，不改任何模型与交付物。
"""
import io, os, math

D = r"J:\temp\stock\training\models\shared-inputs\kline"
CODES = [("hk00700", "腾讯控股"), ("hk00005", "汇丰控股"), ("hk01810", "小米集团-W"),
         ("hk00100", "MINIMAX-W"), ("usNVDA", "英伟达"), ("usGOOGL", "谷歌-A")]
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
                rows.append(dict(date=c[0], last=float(c[2]), chg=float(c[8])))
            except ValueError:
                continue
    rows.sort(key=lambda r: r["date"])
    return rows


def quantile(sorted_xs, q):
    n = len(sorted_xs)
    if n == 0:
        return float("nan")
    pos = q * (n - 1)
    lo = int(math.floor(pos))
    hi = min(lo + 1, n - 1)
    f = pos - lo
    return sorted_xs[lo] * (1 - f) + sorted_xs[hi] * f


def mean(xs):
    return sum(xs) / len(xs) if xs else float("nan")


def pinball(y, qhat, alpha):
    d = y - qhat
    return alpha * d if d >= 0 else (alpha - 1) * d


def ols_beta(X, y):
    """y ~ [1]+X，返回 beta；失败返回 None。"""
    n = len(y)
    k = len(X) + 1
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


def eval_scheme(rr, lo, hi, name):
    """rr/lo/hi 等长；返回覆盖率、平均宽度、pinball。"""
    n = len(rr)
    cov = mean([1.0 if lo[i] <= rr[i] <= hi[i] else 0.0 for i in range(n)])
    wid = mean([hi[i] - lo[i] for i in range(n)])
    pb = mean([pinball(rr[i], lo[i], 0.10) + pinball(rr[i], hi[i], 0.90) for i in range(n)]) / 2
    return cov, wid, pb


def run(code, name):
    rows = load(code)
    if not rows or len(rows) < 200:
        return None
    rr = [r["chg"] for r in rows[1:]]
    n = len(rr)
    res = {}

    # A1 / A2 滚动分位数
    for tag, W in [("A1 滚动60日分位", 60), ("A2 滚动120日分位", 120)]:
        lo, hi, ys = [], [], []
        for t in range(W, n):
            win = sorted(rr[t - W:t])
            lo.append(quantile(win, 0.10))
            hi.append(quantile(win, 0.90))
            ys.append(rr[t])
        res[tag] = eval_scheme(ys, lo, hi, tag)

    # A3 全样本分位（含前视，仅作对照）
    allx = sorted(rr)
    lo = [quantile(allx, 0.10)] * n
    hi = [quantile(allx, 0.90)] * n
    res["A3 全样本分位(前视对照)"] = eval_scheme(rr, lo, hi, "A3")

    # C EWMA σ，正态 80% 区间 (±1.2816σ)
    lam = 0.94
    var = None
    lo, hi, ys = [], [], []
    for t in range(60, n):
        if var is None:
            var = sum(x * x for x in rr[t - 60:t]) / 60.0
        else:
            var = lam * var + (1 - lam) * (rr[t - 1] ** 2)
        sd = math.sqrt(var)
        lo.append(-1.2816 * sd)
        hi.append(1.2816 * sd)
        ys.append(rr[t])
    res["C  EWMA(0.94)正态80%"] = eval_scheme(ys, lo, hi, "C")

    # B HAR 简化：预测 |r|(t+1)，滚动 250 日 OLS，特征 = |r|(t), mean|r|(t-4..t), mean|r|(t-21..t)
    lo, hi, ys = [], [], []
    FEAT = lambda t: [abs(rr[t]), mean([abs(x) for x in rr[t - 4:t + 1]]),
                      mean([abs(x) for x in rr[t - 21:t + 1]])]
    for t in range(300, n):
        Xs, Ys = [], []
        for s in range(t - 250, t):
            Xs.append(FEAT(s))
            Ys.append(abs(rr[s + 1]))
        beta = ols_beta(list(zip(*Xs)) and [list(col) for col in zip(*Xs)], Ys)
        if not beta:
            continue
        f = FEAT(t - 1)
        pred_abs = beta[0] + sum(beta[j + 1] * f[j] for j in range(3))
        pred_abs = max(pred_abs, 1e-6)
        # 用预测 |r| 的倍数近似 80% 区间：对称 ±1.6×E|r|（经验倍数，样本内估）
        lo.append(-1.6 * pred_abs)
        hi.append(1.6 * pred_abs)
        ys.append(rr[t])
    if ys:
        res["B  HAR简化(|r|)±1.6x"] = eval_scheme(ys, lo, hi, "B")

    # 现行口径对照：固定 ±1.0%
    lo = [-1.0] * n
    hi = [1.0] * n
    res["现行 固定±1.0%"] = eval_scheme(rr, lo, hi, "fixed")

    # 恒定宽度 = 全样本 |r| 的 80% 分位（另一种无条件）
    return name, n, res


print("=" * 118)
print("次日涨幅区间方案对比（walk-forward，只用过去数据；名义覆盖率 80%）")
print("=" * 118)
allrows = []
for code, name in CODES:
    r = run(code, name)
    if not r:
        print("%-12s 样本不足，跳过" % name)
        continue
    nm, n, res = r
    allrows.append((nm, n, res))

keys = ["现行 固定±1.0%", "A1 滚动60日分位", "A2 滚动120日分位",
        "A3 全样本分位(前视对照)", "C  EWMA(0.94)正态80%", "B  HAR简化(|r|)±1.6x"]
print("%-12s %6s  %-26s %8s %8s %10s" % ("标的", "n", "方案", "覆盖率", "宽度pct", "pinball"))
for nm, n, res in allrows:
    for k in keys:
        if k not in res:
            continue
        cov, wid, pb = res[k]
        print("%-12s %6d  %-26s %7.1f%% %8.3f %10.4f" % (nm, n, k, cov * 100, wid, pb))
    print("-" * 118)

print()
print("=" * 118)
print("汇总：按方案跨标的平均（覆盖率偏差 = 平均覆盖率 − 80%）")
print("=" * 118)
print("%-26s %10s %10s %12s %14s" % ("方案", "平均覆盖", "偏差pct", "平均宽度", "平均pinball"))
for k in keys:
    cs = [res[k][0] for _, _, res in allrows if k in res]
    ws = [res[k][1] for _, _, res in allrows if k in res]
    ps = [res[k][2] for _, _, res in allrows if k in res]
    if not cs:
        continue
    print("%-26s %9.1f%% %10.1f %12.3f %14.4f" % (
        k, mean(cs) * 100, (mean(cs) - NOM) * 100, mean(ws), mean(ps)))
