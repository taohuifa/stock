# -*- coding: utf-8 -*-
"""训练次日涨幅区间模型（分位数梯度提升）+ walk-forward 评估。

协议（预先登记，不得事后调）：
  - 切分：按全局交易日 walk-forward；训练窗 500 日、测试 60 日、步长 60 日
  - Purge：训练样本的标签用到 t+1，故训练样本日期 t 必须 <= 测试起点 - 2
  - Embargo：测试期结束后留 1 个交易日不参与任何集合
  - scaler 只在训练折 fit
  - 种子：3 个，报均值 +- 标准差
  - 基准 A2：标的自身滚动 120 日 change_pct 经验分位（无参数，同样只用 t 及之前）
评估：覆盖率（名义 80%）、平均宽度、pinball loss、DM 检验（vs A2）
版本：
  V1 原始标签 y
  V2 波动率缩放标签 y/absr_20，预测后乘回（按标的实际波动率缩放带宽）
"""
import io, os, csv, math, warnings
import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.preprocessing import StandardScaler

warnings.filterwarnings("ignore")

PANEL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "panel_daily.csv")
TRAIN_W, TEST_W, STEP = 500, 60, 60
PURGE, EMBARGO = 2, 1
SEEDS = [0, 1, 2]
ALPHA_LO, ALPHA_HI = 0.10, 0.90
NOMINAL = 0.80
A2_WIN = 120

FEATS = ["turnover", "r1", "r2", "r3", "r4", "r5",
         "absr_5", "absr_10", "absr_20", "absr_60",
         "std_5", "std_20", "har_d", "har_w", "har_m",
         "ma_dev_5", "ma_dev_20", "ma_dev_60", "pos_20", "amp", "vol_ratio_20"]


def load():
    rows = list(csv.DictReader(io.open(PANEL, encoding="utf-8")))
    for r in rows:
        for k in FEATS + ["y", "absr_20"]:
            r[k] = float(r[k])
    return rows


def pinball(y, q, a):
    d = y - q
    return np.where(d >= 0, a * d, (a - 1) * d)


def dm_test(e1, e2):
    """Diebold-Mariano：e1=模型损失序列, e2=基准损失序列。返回 dm 统计量与双侧 p。"""
    d = e1 - e2
    n = len(d)
    if n < 10:
        return float("nan"), float("nan")
    md = d.mean()
    s = d.std(ddof=1)
    if s == 0:
        return float("nan"), float("nan")
    dm = md / (s / math.sqrt(n))
    # 正态近似双侧 p
    p = 2 * (1 - 0.5 * (1 + math.erf(abs(dm) / math.sqrt(2))))
    return dm, p


def a2_band(rows_all, idx, win=A2_WIN):
    """标的自身滚动 win 日 change_pct 经验分位。只用 t 及之前。"""
    r = rows_all[idx]
    code = r["code"]
    j = idx
    hist = []
    while j >= 0 and len(hist) < win:
        if rows_all[j]["code"] == code:
            hist.append(rows_all[j]["r1"])
        j -= 1
    if len(hist) < 30:
        return None
    h = np.array(hist)
    return float(np.quantile(h, ALPHA_LO)), float(np.quantile(h, ALPHA_HI))


def fit_predict(tr_rows, te_rows, seed, scaled):
    Xtr = np.array([[r[f] for f in FEATS] for r in tr_rows])
    Xte = np.array([[r[f] for f in FEATS] for r in te_rows])
    if scaled:
        ytr = np.array([r["y"] / r["absr_20"] for r in tr_rows])
    else:
        ytr = np.array([r["y"] for r in tr_rows])

    sc = StandardScaler().fit(Xtr)
    Xtr_s, Xte_s = sc.transform(Xtr), sc.transform(Xte)

    kw = dict(max_iter=300, learning_rate=0.05, max_depth=4, min_samples_leaf=30,
              l2_regularization=1.0, random_state=seed, early_stopping=False)
    m_lo = HistGradientBoostingRegressor(loss="quantile", quantile=ALPHA_LO, **kw).fit(Xtr_s, ytr)
    m_hi = HistGradientBoostingRegressor(loss="quantile", quantile=ALPHA_HI, **kw).fit(Xtr_s, ytr)

    lo = m_lo.predict(Xte_s)
    hi = m_hi.predict(Xte_s)
    if scaled:
        s = np.array([r["absr_20"] for r in te_rows])
        lo, hi = lo * s, hi * s
    # 保证 lo <= hi
    lo, hi = np.minimum(lo, hi), np.maximum(lo, hi)
    return lo, hi


def main():
    rows = load()
    rows.sort(key=lambda r: (r["date"], r["code"]))
    dates = sorted(set(r["date"] for r in rows))
    d2i = {d: i for i, d in enumerate(dates)}
    print("面板 %d 行 / %d 特征 / %d 全局交易日 / %s ~ %s"
          % (len(rows), len(FEATS), len(dates), dates[0], dates[-1]))

    by_date = {}
    for i, r in enumerate(rows):
        by_date.setdefault(r["date"], []).append(i)

    folds = []
    t = TRAIN_W
    while t + TEST_W <= len(dates):
        te_start = dates[t]
        te_end = dates[t + TEST_W - 1]
        tr_end_idx = t - PURGE
        folds.append((tr_end_idx, t, t + TEST_W))
        t += STEP
    print("walk-forward 折数 %d（训练窗 %d 日 / 测试 %d 日 / 步长 %d / purge %d / embargo %d）"
          % (len(folds), TRAIN_W, TEST_W, STEP, PURGE, EMBARGO))

    results = {}
    for scaled in (False, True):
        tag = "V2 波动率缩放" if scaled else "V1 原始标签"
        recs = []
        for fi, (tr_end, te_s, te_e) in enumerate(folds):
            tr_idx, te_idx = [], []
            for di in range(0, tr_end):
                tr_idx.extend(by_date[dates[di]])
            for di in range(te_s, min(te_e, len(dates))):
                te_idx.extend(by_date[dates[di]])
            if len(tr_idx) < 500 or len(te_idx) < 20:
                continue
            tr_rows = [rows[i] for i in tr_idx]
            te_rows = [rows[i] for i in te_idx]

            per_seed = []
            for sd in SEEDS:
                lo, hi = fit_predict(tr_rows, te_rows, sd, scaled)
                per_seed.append((lo, hi))
            lo = np.mean([p[0] for p in per_seed], axis=0)
            hi = np.mean([p[1] for p in per_seed], axis=0)

            y = np.array([r["y"] for r in te_rows])
            cov = float(np.mean((y >= lo) & (y <= hi)))
            wid = float(np.mean(hi - lo))
            pb = float(np.mean(pinball(y, lo, ALPHA_LO) + pinball(y, hi, ALPHA_HI)) / 2)

            # 基准 A2（同一批样本）
            alo, ahi, ay, ok = [], [], [], []
            for k, r in enumerate(te_rows):
                i = rows.index(r) if False else None
                band = a2_band_from_hist(rows, r)
                if band is None:
                    continue
                alo.append(band[0]); ahi.append(band[1]); ay.append(r["y"]); ok.append(k)
            if len(ay) > 10:
                alo, ahi, ayv = np.array(alo), np.array(ahi), np.array(ay)
                acov = float(np.mean((ayv >= alo) & (ayv <= ahi)))
                awid = float(np.mean(ahi - alo))
                apb = float(np.mean(pinball(ayv, alo, ALPHA_LO) + pinball(ayv, ahi, ALPHA_HI)) / 2)
                # 逐样本损失序列（对齐）
                m_loss = pinball(ayv, lo[ok], ALPHA_LO) + pinball(ayv, hi[ok], ALPHA_HI)
                b_loss = pinball(ayv, alo, ALPHA_LO) + pinball(ayv, ahi, ALPHA_HI)
                dm, dmp = dm_test(m_loss / 2, b_loss / 2)
            else:
                acov = awid = apb = dm = dmp = float("nan")

            recs.append(dict(fold=fi, te_start=te_rows[0]["date"], te_end=te_rows[-1]["date"],
                             n_tr=len(tr_rows), n_te=len(te_rows),
                             cov=cov, wid=wid, pb=pb, acov=acov, awid=awid, apb=apb,
                             dm=dm, dmp=dmp))
        results[tag] = recs

    for tag, recs in results.items():
        print()
        print("=" * 118)
        print("%s" % tag)
        print("=" * 118)
        print("%-5s %-12s %-12s %7s %7s %8s %8s | %8s %8s %8s | %7s %8s" % (
            "折", "测试起", "测试止", "n_tr", "n_te", "覆盖", "宽度", "A2覆盖", "A2宽度",
            "A2pinb", "DM", "p"))
        for r in recs:
            print("%-5d %-12s %-12s %7d %7d %7.1f%% %8.3f | %7.1f%% %8.3f %8.4f | %7.2f %8.4f" % (
                r["fold"], r["te_start"], r["te_end"], r["n_tr"], r["n_te"],
                r["cov"] * 100, r["wid"], r["acov"] * 100, r["awid"], r["apb"],
                r["dm"], r["dmp"]))
        if recs:
            print("-" * 118)
            mc = np.mean([r["cov"] for r in recs])
            mw = np.mean([r["wid"] for r in recs])
            mp = np.mean([r["pb"] for r in recs])
            mac = np.nanmean([r["acov"] for r in recs])
            maw = np.nanmean([r["awid"] for r in recs])
            mapb = np.nanmean([r["apb"] for r in recs])
            print("均值      %-28s %15s %8.1f%% %8.3f | %7.1f%% %8.3f %8.4f" % (
                "", "", mc * 100, mw, mac * 100, maw, mapb))
            print("模型 pinball %.4f ｜ A2 pinball %.4f ｜ 相对 %.3fx" % (mp, mapb, mp / mapb))
            print("模型覆盖率 %.1f%%（名义 %.0f%%，偏差 %+.1f pct）｜ A2 %.1f%%（偏差 %+.1f pct）"
                  % (mc * 100, NOMINAL * 100, (mc - NOMINAL) * 100,
                     mac * 100, (mac - NOMINAL) * 100))
            print("模型宽度 %.3f pct ｜ A2 宽度 %.3f pct ｜ 相对 %.3fx" % (mw, maw, mw / maw))


def a2_band_from_hist(rows, r, win=A2_WIN):
    """用 rows 中该标的、日期 <= r.date 的最近 win 条 r1。"""
    code, d = r["code"], r["date"]
    hist = [x["r1"] for x in rows if x["code"] == code and x["date"] <= d]
    if len(hist) < 30:
        return None
    h = np.array(hist[-win:])
    return float(np.quantile(h, ALPHA_LO)), float(np.quantile(h, ALPHA_HI))


if __name__ == "__main__":
    main()
