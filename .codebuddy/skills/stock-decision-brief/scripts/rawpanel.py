# -*- coding: utf-8 -*-
"""原输入面板（唯一事实源）：保存每期完整快照 + 人工输入，扁平化为可训练 CSV。

与 scorelog.py 的分工：
  raw/{run_id}.json     = 原始输入（无损，唯一事实源）
  raw_inputs.csv        = 原始输入扁平表（每期每标的一行，不含任何打分结果）
  scoring_log.csv       = 算法输出（派生表，任何时候都可由原输入 + 当前算法重建）

用法：
  python rawpanel.py --capture --out DIR [--south-market V] [--catalyst ...] [--event ...] [--halt ...]
  python rawpanel.py --bootstrap --glob "J:/temp/stock/.workbuddy/tmp/news*/snapshot.json"
  python rawpanel.py --flatten
  python rawpanel.py --backfill [--today YYYY-MM-DD]
  python rawpanel.py --stats
"""
import argparse, csv, datetime as dt, glob, json, os, sys

from fetch import rows, num, HKT
from scorelog import cell, atomic_csv, fetch_closes, flat_band, label_of, read_log, write_log

HERE = os.path.dirname(os.path.abspath(__file__))
CFG = json.load(open(os.path.join(HERE, "config.json"), encoding="utf-8"))
UNIVERSE = CFG["universe"]["hk"] + CFG["universe"]["us"]
QFIELDS = ["price", "prev_close", "open", "high", "low", "change", "change_percent",
           "volume", "amount", "turnover_rate", "volume_ratio", "range_pct", "avg_price",
           "wb_ratio", "pe_ratio", "pb_ratio", "dividend_ratio_ttm", "total_market_cap",
           "chg_5d", "chg_10d", "chg_20d", "chg_60d", "high_52week", "total_shares",
           "post_market_price", "post_market_price_chg_pct"]

RAW_FIELDS = (
    ["run_id", "snapshot_path", "fetched_at", "fetched_iso", "code", "name", "kind", "bench",
     "q_date"] + ["q_" + f for f in QFIELDS] + ["q_json",
     "b_code", "b_date", "b_price", "b_change_percent",
     "fl_MainNetFlow", "fl_RetailNetFlow", "fl_TotalNetFlow", "fl_MainIn", "fl_MainOut",
     "fl_RetailIn", "fl_RetailOut", "fl_EndDate", "fl_ClosePrice", "fl_json",
     "so_date", "so_ratio", "so_shares", "so_chg_value", "so_chg_shares",
     "so_q_chg_value", "so_q_chg_shares",
     "tech_series_json", "t_date", "t_closePrice", "t_BOLL_LOWER", "t_BOLL_MID", "t_BOLL_UPPER",
     "t_MACD", "t_DIF", "t_DEA", "t_RSI_6", "t_RSI_12", "t_KDJ_J", "t_MA_5", "t_MA_20", "t_MA_60",
     "short_series_json", "sh_last_date", "sh_last_ratio", "sh_last_amount", "sh_last_close",
     "rt_ratingCnt", "rt_ratingBuyCnt", "rt_ratingHoldCnt", "rt_ratingSellCnt",
     "rt_ratingIncCnt", "rt_ratingDecCnt",
     "south_market", "catalyst_json", "event_json", "halt_json", "gaps_json",
     "final", "target", "sample_valid",
     "actual_date", "base_close", "actual_close", "actual_chg", "actual_label",
     "filled_at", "notes"]
)


def workspace(out=None):
    p = os.path.abspath(out) if out else os.getcwd()
    for _ in range(3):
        p = os.path.dirname(p)
    return p


def paths(out=None, override=None):
    if override:
        base = override
    else:
        ws = workspace(out) if out else os.environ.get("STOCK_WORKSPACE")
        if not ws or not os.path.isdir(os.path.join(ws, ".workbuddy")):
            sys.exit("无法确定工作区：请传 --out（本期取数目录）或 --panel（训练面板根目录）")
        base = os.path.join(ws, "training")
    scorecsv = os.environ.get("STOCK_SCORE_LOG") or os.path.join(base, "scoring_log.csv")
    return base, os.path.join(base, "raw"), os.path.join(base, "raw_inputs.csv"), scorecsv


def jd(v):
    return json.dumps(v, ensure_ascii=False, separators=(",", ":"))


def next_weekday(dstr):
    import datetime as _dt
    d = _dt.datetime.strptime(dstr, "%Y-%m-%d").date()
    while True:
        d += _dt.timedelta(days=1)
        if d.weekday() < 5:
            return d.isoformat()


def is_final(it, qdate, iso):
    now = dt.datetime.fromisoformat(iso)
    tz = now.tzinfo
    if it["kind"] in ("hk", "bank"):
        return now >= dt.datetime.strptime(qdate, "%Y-%m-%d").replace(hour=16, minute=10, tzinfo=tz)
    d = dt.datetime.strptime(qdate, "%Y-%m-%d").replace(hour=5, minute=15, tzinfo=tz) + dt.timedelta(days=1)
    return now >= d


def cmd_capture(out, manual, panel=None):
    base, rawdir, _, _ = paths(out, panel)
    os.makedirs(rawdir, exist_ok=True)
    run_id = os.path.basename(os.path.abspath(out))
    snap = json.load(open(os.path.join(out, "snapshot.json"), encoding="utf-8"))
    doc = {"run_id": run_id, "snapshot": snap, "manual_inputs": manual,
           "captured_at": dt.datetime.now(HKT).strftime("%Y-%m-%d %H:%M:%S HKT")}
    p = os.path.join(rawdir, run_id + ".json")
    json.dump(doc, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("capture: %s (%d quotes)" % (p, len(snap.get("quote", {}))))
    return p


def cmd_bootstrap(pattern, out, panel=None):
    base, rawdir, _, _ = paths(out, panel)
    os.makedirs(rawdir, exist_ok=True)
    n = 0
    for f in sorted(glob.glob(pattern)):
        run_id = os.path.basename(os.path.dirname(os.path.abspath(f)))
        p = os.path.join(rawdir, run_id + ".json")
        if os.path.exists(p):
            continue
        snap = json.load(open(f, encoding="utf-8"))
        sd = os.path.join(os.path.dirname(f), "scored.json")
        south = None
        if os.path.exists(sd):
            south = json.load(open(sd, encoding="utf-8")).get("south_market")
        doc = {"run_id": run_id, "snapshot": snap,
               "manual_inputs": {"south_market": south, "catalyst": [], "event": [], "halt": []},
               "captured_at": "历史导入（人工输入仅能恢复全市场南向定值，催化/事件未留档）"}
        json.dump(doc, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        n += 1
    print("bootstrap: 新增 %d 份原始快照" % n)


def flatten_one(doc, rawcsv):
    snap, mi, run_id = doc["snapshot"], doc.get("manual_inputs", {}), doc["run_id"]
    out = []
    for it in UNIVERSE:
        code, kind, bench = it["code"], it["kind"], it["bench"]
        q = snap.get("quote", {}).get(code, {})
        if not q:
            continue
        r = {k: "" for k in RAW_FIELDS}
        r.update({"run_id": run_id, "snapshot_path": rawcsv, "fetched_at": snap.get("fetched_at", ""),
                  "fetched_iso": snap.get("fetched_iso", ""), "code": code, "name": it["name"],
                  "kind": kind, "bench": bench, "q_date": q.get("time", ""), "q_json": jd(q)})
        for f in QFIELDS:
            r["q_" + f] = q.get(f, "")
        b = snap.get("quote", {}).get(bench, {})
        r.update({"b_code": bench, "b_date": b.get("time", ""), "b_price": b.get("price", ""),
                  "b_change_percent": b.get("change_percent", "")})
        fl = snap.get("flow", {}).get(code, {})
        for f in ("MainNetFlow", "RetailNetFlow", "TotalNetFlow", "MainIn", "MainOut",
                  "RetailIn", "RetailOut", "EndDate", "ClosePrice"):
            r["fl_" + f] = fl.get(f, "")
        r["fl_json"] = jd(fl) if fl else ""
        so = snap.get("south", {}).get(code, {})
        for f in ("date", "ratio", "shares", "chg_value", "chg_shares", "q_chg_value", "q_chg_shares"):
            r["so_" + f] = so.get(f, "")
        tech = snap.get("tech", {}).get(code, []) or []
        r["tech_series_json"] = jd(tech)
        if tech:
            t = tech[-1]
            r["t_date"] = t.get("date", "")
            for f in ("closePrice", "BOLL_LOWER", "BOLL_MID", "BOLL_UPPER", "MACD", "DIF", "DEA",
                      "RSI_6", "RSI_12", "KDJ_J", "MA_5", "MA_20", "MA_60"):
                r["t_" + f] = t.get(f, "")
        sh = snap.get("short", {}).get(code, []) or []
        r["short_series_json"] = jd(sh)
        valid = [x for x in sh if x.get("ratio") is not None]
        if valid:
            last = valid[-1]
            r.update({"sh_last_date": last.get("date", ""), "sh_last_ratio": last.get("ratio", ""),
                      "sh_last_amount": last.get("amount", ""), "sh_last_close": last.get("close", "")})
        rt = snap.get("rating", {}).get(code, {})
        for f in ("ratingCnt", "ratingBuyCnt", "ratingHoldCnt", "ratingSellCnt", "ratingIncCnt", "ratingDecCnt"):
            r["rt_" + f] = rt.get(f, "")
        r.update({"south_market": mi.get("south_market", ""), "catalyst_json": jd(mi.get("catalyst", [])),
                  "event_json": jd(mi.get("event", [])), "halt_json": jd(mi.get("halt", [])),
                  "gaps_json": jd(snap.get("gaps", []))})
        qdate = q.get("time", "")
        final = is_final(it, qdate, snap["fetched_iso"]) if qdate else False
        r["final"] = 1 if final else 0
        r["target"] = next_weekday(qdate) if (qdate and final) else qdate
        r["sample_valid"] = 1 if (final and r["target"] > qdate) else 0
        out.append(r)
    return out


def cmd_flatten(out=None, override=None):
    base, rawdir, rawcsv, _ = paths(out, override)
    old = {}
    if os.path.exists(rawcsv):
        with open(rawcsv, "r", encoding="utf-8-sig", newline="") as f:
            for r in csv.DictReader(f):
                old[(r.get("run_id", ""), r.get("code", ""))] = r
    recs = []
    for p in sorted(glob.glob(os.path.join(rawdir, "*.json"))):
        doc = json.load(open(p, encoding="utf-8"))
        for r in flatten_one(doc, p):
            prev = old.get((r["run_id"], r["code"]), {})
            for k in ("actual_date", "base_close", "actual_close", "actual_chg", "actual_label",
                      "filled_at", "notes"):
                if prev.get(k):
                    r[k] = prev[k]
            recs.append(r)
    write_raw(rawcsv, recs)
    print("flatten: %d 行 / %d 列 -> %s" % (len(recs), len(RAW_FIELDS), rawcsv))


def cmd_backfill(out=None, override=None, today=None):
    base, _, rawcsv, scorecsv = paths(out, override)
    today = today or dt.datetime.now(HKT).strftime("%Y-%m-%d")
    recs = read_raw(rawcsv)
    pend = [r for r in recs if r.get("sample_valid") == "1"
            and not str(r.get("actual_chg", "")).strip() and r.get("target", "") <= today]
    if pend:
        codes = sorted(set(r["code"].split(".")[0] for r in pend))
        start = min(r["q_date"] for r in pend if r.get("q_date"))
        closes = fetch_closes(codes, start, today)
        now = dt.datetime.now(HKT).strftime("%Y-%m-%d %H:%M:%S HKT")
        n, miss = 0, 0
        for r in pend:
            kc = r["code"].split(".")[0]
            bc, ac = closes.get((kc, r["q_date"])), closes.get((kc, r["target"]))
            if bc is None or ac is None or bc == 0:
                miss += 1
                r["notes"] = "K线缺口：基准日或目标日收盘价未取到"
                continue
            chg = (ac / bc - 1) * 100
            r.update({"actual_date": r["target"], "base_close": round(bc, 4), "actual_close": round(ac, 4),
                      "actual_chg": round(chg, 4),
                      "actual_label": label_of(chg, flat_band(CFG, r["kind"])),
                      "filled_at": now, "notes": ""})
            n += 1
        write_raw(rawcsv, recs)
        print("backfill raw: 回填 %d 行，缺口 %d 行" % (n, miss))
    else:
        print("backfill raw: 无待回填行")
    sync_scores(scorecsv, recs)  # 即便本期无新增，也补同步（含上次被占用而降级的写入）


def sync_scores(scorecsv, recs):
    """把实况标签同步到派生表，避免两张表口径分叉。"""
    if not os.path.exists(scorecsv):
        return
    s = read_log(scorecsv)
    idx = {(r["run_id"], r["code"]): r for r in recs}
    for r in s:
        src = idx.get((r.get("run_id", ""), r.get("code", "")))
        if not src or not str(src.get("actual_chg", "")).strip():
            continue
        r.update({"actual_date": src["actual_date"], "base_close": src["base_close"],
                  "actual_close": src["actual_close"], "actual_chg": src["actual_chg"],
                  "actual_label": src["actual_label"],
                  "hit": 1 if src["actual_label"] == r.get("conclusion") else 0,
                  "filled_at": src["filled_at"],
                  "sample_valid": src.get("sample_valid", r.get("sample_valid", "")),
                  "notes": ""})
    write_log(scorecsv, s)


def read_raw(path):
    if not os.path.exists(path):
        return []
    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def write_raw(path, recs):
    return atomic_csv(path, RAW_FIELDS, recs)


def cmd_stats(out=None, override=None):
    _, _, rawcsv, _ = paths(out, override)
    recs = read_raw(rawcsv)
    ok = [r for r in recs if r.get("sample_valid") == "1" and str(r.get("actual_chg", "")).strip()]
    print("原输入面板：%d 行 / %d 列 ｜ 可训练 %d ｜ 待回填 %d ｜ %s" % (
        len(recs), len(RAW_FIELDS), len(ok),
        sum(1 for r in recs if r.get("sample_valid") == "1" and not str(r.get("actual_chg", "")).strip()), rawcsv))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=None, help="本期取数目录（capture 用，也用于推导面板路径）")
    ap.add_argument("--panel", default=None, help="训练面板根目录，默认 <workspace>/training")
    ap.add_argument("--score-log", default=None, help="派生表 scoring_log.csv 路径（同步实况标签用）")
    ap.add_argument("--glob", default=None)
    ap.add_argument("--today", default=None)
    ap.add_argument("--south-market", default=None)
    ap.add_argument("--catalyst", action="append", default=[])
    ap.add_argument("--event", action="append", default=[])
    ap.add_argument("--halt", action="append", default=[])
    ap.add_argument("--capture", action="store_true")
    ap.add_argument("--bootstrap", action="store_true")
    ap.add_argument("--flatten", action="store_true")
    ap.add_argument("--backfill", action="store_true")
    ap.add_argument("--stats", action="store_true")
    a = ap.parse_args()
    if a.score_log:
        os.environ["STOCK_SCORE_LOG"] = os.path.abspath(a.score_log)
    if a.capture:
        cmd_capture(a.out, {"south_market": a.south_market, "catalyst": a.catalyst,
                            "event": a.event, "halt": a.halt}, a.panel)
    if a.bootstrap:
        cmd_bootstrap(a.glob, a.out, a.panel)
    if a.capture or a.bootstrap or a.flatten:
        cmd_flatten(a.out, a.panel)
    if a.backfill:
        cmd_backfill(a.out, a.panel, a.today)
    if a.stats:
        cmd_stats(a.out, a.panel)
    if not any((a.capture, a.bootstrap, a.flatten, a.backfill, a.stats)):
        print(__doc__)


if __name__ == "__main__":
    main()
