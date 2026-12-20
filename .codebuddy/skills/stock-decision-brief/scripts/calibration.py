# -*- coding: utf-8 -*-
"""A 路线 · 事后概率校准（有序 logit / Platt 族）+ Brier·ECE 诊断。纯标准库，无三方依赖。

把合成分 S（−1~+1）映射为 P(看跌 / 震荡 / 看涨)，用已回填次日实况的样本拟合：
    P(y<=看跌) = σ(τ0 − β·S)
    P(y<=震荡) = σ(τ1 − β·S)   τ1 = τ0 + exp(δ)  保证 τ0 < τ1
    P(看涨) = 1 − σ(τ1 − β·S)
三个参数、天然概率和为 1 且方向有序，适合本项目小样本。样本不足时写 enabled=false（恒等冷启动）。

用法：python calibration.py --log PATH [--panel PANEL_DIR] [--out calibration.json] [--stats]

P0（2026-12-04）：取样优先走「原输入事实源 raw_inputs.csv + 重放分数 replayed_scores.csv」，
按 (code, q_date, target) 去重并按 kind 分组报告；派生表 scoring_log.csv 仅作回退。
起因：派生表被 Excel 独占后冻结在 11/25，校准器只读到 7 条样本，与 docs/10 §9.1
「原输入是唯一事实源、派生表被占用不影响训练」相悖。enabled 判定逻辑保持不变。
"""
import argparse, csv, json, math, os, datetime as dt

HERE = os.path.dirname(os.path.abspath(__file__))
HKT = dt.timezone(dt.timedelta(hours=8))
LAB2Y = {"看跌": 0, "震荡": 1, "看涨": 2}


def sig(z):
    if z >= 0:
        return 1.0 / (1.0 + math.exp(-min(z, 60)))
    e = math.exp(max(z, -60))
    return e / (1.0 + e)


def probs(S, p):
    beta, tau0, delta = p
    tau1 = tau0 + math.exp(max(-8, min(8, delta)))
    q0 = sig(tau0 - beta * S)
    q1 = sig(tau1 - beta * S)
    return [q0, max(0.0, q1 - q0), max(0.0, 1.0 - q1)]  # 0=看跌 1=震荡 2=看涨


def _read(path):
    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def samples_from_log(path):
    """回退路径：从派生表 scoring_log.csv 取样（旧逻辑，保留兼容）。"""
    if not os.path.exists(path):
        return []
    rs = [r for r in _read(path)
          if r.get("sample_valid") == "1" and str(r.get("actual_chg", "")).strip()
          and r.get("actual_label") in LAB2Y and str(r.get("S", "")).strip()]
    ded = {}
    for r in rs:
        ded[(r["code"], r["quote_date"], r["target"])] = r
    out = []
    for r in ded.values():
        try:
            out.append((float(r["S"]), LAB2Y[r["actual_label"]]))
        except (ValueError, TypeError):
            continue
    return out


def samples_from_panel(rawcsv, repcsv, cfg):
    """P0（2026-12-04）：从原输入事实源 + 重放分数取样，派生表被占用/丢失不再影响训练。

    docs/10 §9.1：raw_inputs.csv 是唯一事实源，replayed_scores.csv 是当前算法重放的派生分数。
    docs/10 §9.3：按 (code, q_date, target) 去重，并按 kind 分组报告（不混算）。
    """
    S = {(r.get("run_id", ""), r.get("code", "")): str(r.get("S", "")).strip()
         for r in _read(repcsv)}
    valid = [r for r in _read(rawcsv)
             if r.get("sample_valid") == "1" and str(r.get("actual_chg", "")).strip()
             and r.get("actual_label") in LAB2Y]
    # 同一 (code, 基准日, 目标日) 只需一条；同日多次重拉的 run 优先取能 join 到重放 S 的那条
    ded = {}
    for r in valid:
        k = (r["code"], r["q_date"], r["target"])
        has = bool(S.get((r["run_id"], r["code"])))
        prev = ded.get(k)
        if prev is None or (has and not bool(S.get((prev["run_id"], prev["code"])))):
            ded[k] = r
    data, groups, miss = [], {}, 0
    for r in ded.values():
        s = S.get((r["run_id"], r["code"]), "")
        if not s:
            miss += 1
            continue
        try:
            y = LAB2Y[r["actual_label"]]
            data.append((float(s), y))
        except (ValueError, TypeError):
            miss += 1
            continue
        g = groups.setdefault(r.get("kind", "unknown"),
                              {"n": 0, "labels": {"看跌": 0, "震荡": 0, "看涨": 0}})
        g["n"] += 1
        g["labels"][r["actual_label"]] += 1
    for g in groups.values():
        g["gate_ok"] = bool(g["n"] >= cfg["min_samples"]
                            and min(g["labels"].values()) >= cfg["min_per_class"])
    meta = {"n_independent": len(ded), "n_without_S": miss, "by_kind": groups,
            "sample_source": "raw_inputs.csv + replayed_scores.csv"}
    return data, meta


def samples(path, cfg, panel=None):
    """优先事实源；事实源/重放表缺失或读取异常时回退派生表，保证 run.py 不中断。"""
    base = panel or os.path.dirname(os.path.abspath(path))
    rawcsv, repcsv = os.path.join(base, "raw_inputs.csv"), os.path.join(base, "replayed_scores.csv")
    if os.path.exists(rawcsv) and os.path.exists(repcsv):
        try:
            data, meta = samples_from_panel(rawcsv, repcsv, cfg)
            meta["fallback"] = False
            return data, meta
        except Exception as e:
            print("WARN 事实源取样失败，回退派生表：%s" % e)
    return samples_from_log(path), {"n_independent": None, "n_without_S": None,
                                    "by_kind": {}, "sample_source": "scoring_log.csv",
                                    "fallback": True}


def neg_ll(p, data, l2):
    tot = l2 * sum(x * x for x in p)
    for S, y in data:
        pr = probs(S, p)[y]
        tot -= math.log(max(pr, 1e-12))
    return tot


def fit(data, cfg):
    p = [2.0, -0.5, 0.0]
    lr, l2, iters = cfg["lr"], cfg["l2"], cfg["iters"]
    best, bestloss = p[:], neg_ll(p, data, l2)
    for _ in range(iters):
        g = []
        for i in range(3):
            a, b = p[:], p[:]
            a[i] += 1e-4
            b[i] -= 1e-4
            g.append((neg_ll(a, data, l2) - neg_ll(b, data, l2)) / 2e-4)
        step = [lr * x for x in g]
        step = [max(-0.5, min(0.5, x)) for x in step]
        p = [p[i] - step[i] for i in range(3)]
        p[2] = max(-8, min(8, p[2]))
        loss = neg_ll(p, data, l2)
        if loss < bestloss:
            bestloss, best = loss, p[:]
        if max(abs(x) for x in step) < 1e-7:
            break
    return best


def diagnostics(p, data, enabled):
    if not enabled or not data:
        return {"brier": None, "brier_baseline": None, "ece": None, "reliability": []}
    cnt = [0, 0, 0]
    for _, y in data:
        cnt[y] += 1
    n = len(data)
    prior = [c / n for c in cnt]
    bs = bs0 = 0.0
    bins = {}
    for S, y in data:
        pv = probs(S, p)
        bs += sum((pv[j] - (1.0 if j == y else 0.0)) ** 2 for j in range(3)) / 3.0
        bs0 += sum((prior[j] - (1.0 if j == y else 0.0)) ** 2 for j in range(3)) / 3.0
        k = max(0, min(4, int(max(pv) * 5)))
        b = bins.setdefault(k, [0, 0.0, 0])
        b[0] += 1
        b[1] += max(pv)
        b[2] += 1 if pv.index(max(pv)) == y else 0
    ece = sum((b[0] / n) * abs(b[1] / b[0] - b[2] / b[0]) for b in bins.values())
    rel = [{"bin": k, "n": b[0], "avg_conf": round(b[1] / b[0], 4), "acc": round(b[2] / b[0], 4)}
           for k, b in sorted(bins.items())]
    return {"brier": round(bs / n, 4), "brier_baseline": round(bs0 / n, 4),
            "ece": round(ece, 4), "reliability": rel}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--log", required=True)
    ap.add_argument("--out", default=os.path.join(HERE, "calibration.json"))
    ap.add_argument("--panel", default=None, help="训练面板根目录，默认由 --log 所在目录推导")
    ap.add_argument("--stats", action="store_true")
    a = ap.parse_args()
    cfg = json.load(open(os.path.join(HERE, "config.json"), encoding="utf-8"))["calibration"]
    data, meta = samples(a.log, cfg, a.panel)
    cnt = [sum(1 for _, y in data if y == k) for k in range(3)]
    ok = (len(data) >= cfg["min_samples"] and min(cnt) >= cfg["min_per_class"])
    p = fit(data, cfg) if ok else [2.0, -0.5, 0.0]
    diag = diagnostics(p, data, ok)
    state = {
        "enabled": ok, "method": "ordered_logit" if ok else "identity_cold_start",
        "beta": round(p[0], 6), "tau0": round(p[1], 6),
        "tau1": round(p[1] + math.exp(max(-8, min(8, p[2]))), 6),
        "l2": cfg["l2"], "n_samples": len(data), "min_samples": cfg["min_samples"],
        "min_per_class": cfg["min_per_class"], "class_counts": {"看跌": cnt[0], "震荡": cnt[1], "看涨": cnt[2]},
        "brier": diag["brier"], "brier_baseline": diag["brier_baseline"], "ece": diag["ece"],
        "reliability": diag["reliability"],
        # P0 观测字段：顶层 schema 不变，score.py 只读上面这些键，新增字段向后兼容
        "sample_source": meta["sample_source"],
        "n_independent": meta["n_independent"],
        "n_without_S": meta["n_without_S"],
        "by_kind": meta["by_kind"],
        "grouping_note": "docs/10 §9.3 要求按 kind 分组不得混算；此处仅报告分组门槛，未接管 enabled 判定（待规范确认）",
        "fitted_at": dt.datetime.now(HKT).strftime("%Y-%m-%d %H:%M:%S HKT") if ok else None,
        "notes": "样本达标，已拟合校准器" if ok else
                 "样本不足，冷启动：不拟合、不伪造概率；每期落库并回填实况，达标后自动启用",
    }
    json.dump(state, open(a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("calibration: enabled=%s n=%d (跌/震/涨 %d/%d/%d) 门槛 %d/类%d Brier=%s ECE=%s" % (
        state["enabled"], len(data), cnt[0], cnt[1], cnt[2], cfg["min_samples"],
        cfg["min_per_class"], state["brier"], state["ece"]))
    print("取样来源=%s 独立样本=%s 缺重放S=%s 分组=%s" % (
        meta["sample_source"], meta["n_independent"], meta["n_without_S"],
        {k: v["n"] for k, v in meta["by_kind"].items()}))
    if a.stats:
        print(json.dumps(state, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
