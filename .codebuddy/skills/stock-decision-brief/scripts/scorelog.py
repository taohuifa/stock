# -*- coding: utf-8 -*-
"""评分明细 CSV 落库 / 历史导入 / 次日实况回填。

每期每只标的一行，含六因子读数、合成分、结论、置信度、校准状态与待回填的次日实况，
形成可直接用于训练校准器的 (score, outcome) 面板。

用法：
  python scorelog.py --append --scored DIR/scored.json [--log PATH]
  python scorelog.py --bootstrap --glob "J:/temp/stock/.workbuddy/tmp/news*/scored.json" [--log PATH]
  python scorelog.py --backfill [--log PATH] [--today YYYY-MM-DD]
  python scorelog.py --stats [--log PATH]
"""
import argparse, csv, datetime as dt, glob, json, os, sys

from fetch import run, rows, num, HKT

FIELDS = (
    ["run_id", "model_version", "fetched_at", "scored_at", "code", "name", "kind",
     "quote_date", "base", "target", "final", "price", "chg", "amount", "volume_ratio"]
    + ["F%d_%s" % (i, k) for i in range(1, 7) for k in ("score", "c", "w", "reading", "signal")]
    + ["S", "A", "C", "D", "Ap", "active", "evidence", "discount", "disc_why",
       "calib_enabled", "calib_method", "p_up", "p_flat", "p_down", "p_max", "sharpness",
       "ece", "brier", "n_samples", "calib_agreement", "conclusion", "confidence", "band", "confidence_semantics",
       "support", "resist", "mid_label", "mid_why", "reason",
       "actual_date", "actual_close", "base_close", "actual_chg", "actual_label", "hit",
       "sample_valid", "filled_at", "notes"]
)


def default_log(out=None):
    """out 通常是 <workspace>/.workbuddy/tmp/newsNNN；上溯三级得到 workspace。"""
    if out:
        p = os.path.abspath(out)
        for _ in range(3):
            p = os.path.dirname(p)
        return os.path.join(p, "training", "scoring_log.csv")
    return os.path.join(os.getcwd(), "training", "scoring_log.csv")


def read_log(path):
    if not os.path.exists(path):
        return []
    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def cell(v):
    if v is None:
        return ""
    if isinstance(v, (list, tuple)):
        return "；".join(str(x) for x in v)
    return v


def atomic_csv(path, fields, recs):
    """原子替换写入。目标被 Excel / 预览器独占时降级到 .locked-*.csv 并警告，
    不中断自动化；文件解锁后重跑 --backfill 会自动补同步。"""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        for r in recs:
            w.writerow({k: cell(r.get(k, "")) for k in fields})
    try:
        os.replace(tmp, path)
        if os.path.exists(path + ".pending.csv"):  # 解锁后成功写入，自动清理待同步副本
            try:
                os.remove(path + ".pending.csv")
            except OSError:
                pass
        return path
    except PermissionError:
        alt = path + ".pending.csv"  # 固定名，避免每次被锁都累积一个新文件
        try:
            os.replace(tmp, alt)
        except PermissionError:
            alt = "%s.pending-%s.csv" % (path, dt.datetime.now(HKT).strftime("%Y%m%d-%H%M%S"))
            os.replace(tmp, alt)
        print("WARN %s 被占用，本次降级写入 %s（关闭该文件后重跑 --backfill 可同步）" % (
            os.path.basename(path), os.path.basename(alt)))
        return alt


def write_log(path, recs):
    return atomic_csv(path, FIELDS, recs)


def flat_band(cfg, kind):
    t = cfg["thresholds"]["flat_band_pct"]
    return t["index_bank"] if kind in ("bank", "usidx") else t["stock"]


def levels_text(lv, key):
    return "／".join("%.2f(%s)" % (v, n) for v, n in lv.get(key, [])) or "—"


def row_from_card(run_id, c, cfg):
    r = c.get("result", {})
    res = {k: "" for k in FIELDS}
    res.update({
        "run_id": run_id, "model_version": r.get("model_version", "v1"),
        "fetched_at": c.get("_fetched_at", ""), "scored_at": c.get("_now", ""),
        "code": c["code"], "name": c["name"], "kind": c["kind"],
        "quote_date": c.get("quote_date", ""), "base": c.get("base", ""), "target": c.get("target", ""),
        "final": 1 if c.get("final") else 0, "price": c.get("price", ""), "chg": c.get("chg", ""),
        "amount": c.get("_amount", ""), "volume_ratio": c.get("_volume_ratio", ""),
        "S": r.get("S", ""), "A": r.get("A", ""), "C": r.get("C", ""),
        "D": r.get("D", ""), "Ap": r.get("Ap", ""), "active": r.get("active", ""),
        "evidence": r.get("evidence", ""),
        "discount": r.get("discount", ""), "disc_why": r.get("disc_why", r.get("cap_why", "")),
        "calib_enabled": 1 if r.get("calib_enabled") else 0, "calib_method": r.get("calib_method", ""),
        "p_up": r.get("p_up", ""), "p_flat": r.get("p_flat", ""), "p_down": r.get("p_down", ""),
        "p_max": r.get("p_max", ""), "sharpness": r.get("sharpness", ""),
        "ece": r.get("ece", ""), "brier": r.get("brier", ""), "n_samples": r.get("n_samples", ""),
        "calib_agreement": r.get("calib_agreement", ""),
        "conclusion": r.get("conclusion", ""), "confidence": r.get("confidence", ""),
        "band": r.get("band", ""), "confidence_semantics": r.get("confidence_semantics", "证据强度（未校准）"),
        "support": levels_text(c.get("levels", {}), "support"), "resist": levels_text(c.get("levels", {}), "resist"),
        "mid_label": (c.get("mid") or ["", ""])[0], "mid_why": (c.get("mid") or ["", ""])[1],
        "reason": c.get("reason", ""),
        "sample_valid": 1 if (c.get("final") and c.get("target", "") > c.get("quote_date", "")) else 0,
        "notes": "",
    })
    for i in range(1, 7):
        k = "F%d" % i
        f = (c.get("factors") or {}).get(k, {})
        w = (c.get("weights") or {}).get(k, "")
        res[k + "_score"] = f.get("score", "")
        res[k + "_c"] = f.get("c", "")
        res[k + "_w"] = w
        res[k + "_reading"] = f.get("reading", "")
        res[k + "_signal"] = f.get("signal", "")
    return res


def scored_to_rows(path, cfg, model_version="v1"):
    d = json.load(open(path, encoding="utf-8"))
    run_id = os.path.basename(os.path.dirname(os.path.abspath(path)))
    out = []
    q = d.get("quote_meta") or d.get("_quote") or {}
    if not q:
        sp = os.path.join(os.path.dirname(os.path.abspath(path)), "snapshot.json")
        if os.path.exists(sp):
            q = (json.load(open(sp, encoding="utf-8")) or {}).get("quote", {})
    for c in d.get("cards", []):
        if "error" in c:
            continue
        c = dict(c)
        c["_fetched_at"] = d.get("fetched_at", "")
        c["_now"] = d.get("now", "")
        qq = q.get(c["code"], {})
        c["_amount"] = qq.get("amount", "")
        c["_volume_ratio"] = qq.get("volume_ratio", "")
        c["result"] = dict(c.get("result", {}))
        c["result"]["model_version"] = model_version
        out.append(row_from_card(run_id, c, cfg))
    return out


def merge(recs, new, key=("run_id", "code")):
    idx = {tuple(r.get(k, "") for k in key): i for i, r in enumerate(recs)}
    for n in new:
        k = tuple(n.get(x, "") for x in key)
        if k in idx:
            recs[idx[k]] = n
        else:
            idx[k] = len(recs)
            recs.append(n)
    return recs


def kcode(c):
    return c.split(".")[0]


def fetch_closes(codes, start, end):
    """{(归一化代码, 日期): 收盘价}；批量日 K，失败或空则逐只再试一次 limit 模式。"""
    out = {}
    if not codes:
        return out
    def parse(txt):
        for r in rows(txt):
            c, d = r.get("code"), r.get("date")
            v = num(r.get("last"))
            if c and d and v is not None:
                out[(c, d)] = v
    try:
        parse(run(["kline", ",".join(codes), "--period", "day",
                   "--start", start, "--end", end, "--limit", "200"]))
    except Exception as e:
        print("kline 批量失败：%s" % e)
    for c in codes:
        if not any(k[0] == c for k in out):
            try:
                parse(run(["kline", c, "--period", "day", "--limit", "30"]))
            except Exception:
                pass
    return out


def label_of(chg, band):
    if chg > band:
        return "看涨"
    if chg < -band:
        return "看跌"
    return "震荡"


def cmd_backfill(path, cfg, today):
    recs = read_log(path)
    pend = [r for r in recs if r.get("sample_valid") == "1"
            and not str(r.get("actual_chg", "")).strip()
            and r.get("target", "") <= today]
    if not pend:
        print("backfill: 无待回填行")
        return 0
    codes = sorted(set(kcode(r["code"]) for r in pend))
    start = min(r["quote_date"] for r in pend)
    closes = fetch_closes(codes, start, today)
    now = dt.datetime.now(HKT).strftime("%Y-%m-%d %H:%M:%S HKT")
    n, miss = 0, 0
    for r in pend:
        kc = kcode(r["code"])
        bc = closes.get((kc, r["quote_date"]))
        ac = closes.get((kc, r["target"]))
        if bc is None or ac is None or bc == 0:
            miss += 1
            r["notes"] = "K线缺口：基准日或目标日收盘价未取到（%s→%s）" % (r["quote_date"], r["target"])
            continue
        chg = (ac / bc - 1) * 100
        band = flat_band(cfg, r["kind"])
        lab = label_of(chg, band)
        r.update({"actual_date": r["target"], "base_close": round(bc, 4), "actual_close": round(ac, 4),
                  "actual_chg": round(chg, 4), "actual_label": lab,
                  "hit": 1 if lab == r.get("conclusion") else 0,
                  "filled_at": now, "notes": ""})
        n += 1
    write_log(path, recs)
    print("backfill: 回填 %d 行，缺口 %d 行，CSV=%s" % (n, miss, path))
    return n


def cmd_stats(path, cfg):
    recs = read_log(path)
    ok = [r for r in recs if r.get("sample_valid") == "1" and str(r.get("actual_chg", "")).strip()]
    print("总行数 %d ｜ 可训练样本 %d ｜ 待回填 %d" % (
        len(recs), len(ok), sum(1 for r in recs if r.get("sample_valid") == "1" and not str(r.get("actual_chg", "")).strip())))
    if ok:
        print("命中 %d / %d = %.1f%%" % (sum(1 for r in ok if r.get("hit") == "1"), len(ok),
                                        100.0 * sum(1 for r in ok if r.get("hit") == "1") / len(ok)))
        labs = {}
        for r in ok:
            labs[r.get("actual_label", "")] = labs.get(r.get("actual_label", ""), 0) + 1
        print("实况类别分布：", labs)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--log", default=None)
    ap.add_argument("--out", default=None, help="本期取数目录，用于推导默认 CSV 路径")
    ap.add_argument("--scored", default=None)
    ap.add_argument("--glob", default=None)
    ap.add_argument("--today", default=dt.datetime.now(HKT).strftime("%Y-%m-%d"))
    ap.add_argument("--append", action="store_true")
    ap.add_argument("--bootstrap", action="store_true")
    ap.add_argument("--backfill", action="store_true")
    ap.add_argument("--stats", action="store_true")
    a = ap.parse_args()
    here = os.path.dirname(os.path.abspath(__file__))
    cfg = json.load(open(os.path.join(here, "config.json"), encoding="utf-8"))
    path = a.log or default_log(a.out)
    recs = read_log(path)
    if a.bootstrap:
        n = 0
        for f in sorted(glob.glob(a.glob)):
            new = scored_to_rows(f, cfg, "v1")
            merge(recs, new)
            n += len(new)
        print("bootstrap: 导入 %d 行（%s）" % (n, a.glob))
    if a.append:
        if not a.scored:
            sys.exit("--append 需要 --scored")
        new = scored_to_rows(a.scored, cfg, "v2")
        merge(recs, new)
        print("append: 写入 %d 行，run_id=%s" % (len(new), os.path.basename(os.path.dirname(os.path.abspath(a.scored)))))
    if a.bootstrap or a.append:
        write_log(path, recs)
    if a.backfill:
        cmd_backfill(path, cfg, a.today)
    if a.stats:
        cmd_stats(path, cfg)
    if not any((a.append, a.bootstrap, a.backfill, a.stats)):
        print("CSV：%s ｜ 现有 %d 行" % (path, len(recs)))


if __name__ == "__main__":
    main()
