# -*- coding: utf-8 -*-
"""重放：只用「原输入面板」+ 当前算法，重算出全部历史分数。

原输入是唯一事实源；分数是派生值，任何时候改了算法/阈值，跑一遍本脚本即可得到统一口径的具体值，
不必保留历史打分结果，也不会出现「旧算法分数和新算法混在一张表里」。

用法：
  python replay.py --all                      # 重放全部原始快照 -> replayed_scores.csv
  python replay.py --run-id news1550 --check # 重放单期并与派生表 v2 行逐卡比对
"""
import argparse, csv, datetime as dt, glob, json, os, subprocess, sys

from scorelog import atomic_csv

HERE = os.path.dirname(os.path.abspath(__file__))
HKT = dt.timezone(dt.timedelta(hours=8))
FIELDS = ["run_id", "code", "name", "model_version", "source_snapshot", "replayed_at",
          "conclusion", "confidence", "band", "S", "A", "C", "D", "Ap", "active",
          "evidence", "discount", "calib_enabled", "p_up", "p_flat", "p_down",
          "sharpness", "ece", "brier", "n_samples", "quote_date", "target"]


def panel_dir(out=None, override=None):
    if override:
        return override
    p = os.path.abspath(out) if out else os.environ.get("STOCK_WORKSPACE")
    if not p:
        sys.exit("请传 --panel 或设置 STOCK_WORKSPACE")
    for _ in range(3):
        p = os.path.dirname(p)
    return os.path.join(p, "training")


def replay_one(path, workdir):
    doc = json.load(open(path, encoding="utf-8"))
    run_id = doc["run_id"]
    d = os.path.join(workdir, run_id)
    os.makedirs(d, exist_ok=True)
    snap_p = os.path.join(d, "snapshot.json")
    json.dump(doc["snapshot"], open(snap_p, "w", encoding="utf-8"), ensure_ascii=False)
    mi = doc.get("manual_inputs", {})
    args = [sys.executable, "score.py", "--snap", snap_p, "--out", os.path.join(d, "scored.json")]
    if mi.get("south_market") is not None:
        args += ["--south-market", str(mi["south_market"])]
    for k in ("catalyst", "event", "halt"):
        for v in (mi.get(k) or []):
            args += ["--" + k, str(v)]
    r = subprocess.run(args, cwd=HERE, capture_output=True)
    if r.returncode:
        raise RuntimeError("重放 %s 失败：%s" % (run_id, r.stderr.decode("utf-8", "replace")[-400:]))
    scored = json.load(open(os.path.join(d, "scored.json"), encoding="utf-8"))
    now = dt.datetime.now(HKT).strftime("%Y-%m-%d %H:%M:%S HKT")
    rows = []
    for c in scored.get("cards", []):
        if "error" in c:
            continue
        x = c["result"]
        rows.append({"run_id": run_id, "code": c["code"], "name": c["name"],
                     "model_version": x.get("model_version", ""), "source_snapshot": path,
                     "replayed_at": now, "conclusion": x["conclusion"], "confidence": x["confidence"],
                     "band": x["band"], "S": x["S"], "A": x["A"], "C": x["C"], "D": x["D"],
                     "Ap": x["Ap"], "active": x.get("active", ""), "evidence": x.get("evidence", ""),
                     "discount": x.get("discount", ""), "calib_enabled": x.get("calib_enabled", ""),
                     "p_up": x.get("p_up", ""), "p_flat": x.get("p_flat", ""), "p_down": x.get("p_down", ""),
                     "sharpness": x.get("sharpness", ""), "ece": x.get("ece", ""),
                     "brier": x.get("brier", ""), "n_samples": x.get("n_samples", ""),
                     "quote_date": c.get("quote_date", ""), "target": c.get("target", "")})
    return rows


def check(base, rows):
    p = os.path.join(base, "scoring_log.csv")
    if not os.path.exists(p):
        print("check: 无派生表，跳过")
        return
    with open(p, "r", encoding="utf-8-sig", newline="") as f:
        s = {(r["run_id"], r["code"]): r for r in csv.DictReader(f) if r.get("model_version") == "v2"}
    pairs = [(r, s.get((r["run_id"], r["code"]))) for r in rows if (r["run_id"], r["code"]) in s]
    if not pairs:
        print("check: 派生表无 v2 行可比（历史均为 v1，算法已变，差异属预期）")
        return
    bad = 0
    for r, o in pairs:
        for k in ("conclusion", "confidence", "S"):
            a, b = str(r[k]), str(o.get(k, ""))
            try:
                same = abs(float(a) - float(b)) < 1e-6
            except (ValueError, TypeError):
                same = a == b
            if not same:
                bad += 1
                print("  DIFF %s/%s %s: 重放=%s 派生表=%s" % (r["run_id"], r["code"], k, a, b))
    print("check: 比对 %d 张 v2 卡，%s" % (len(pairs), "全部一致" if bad == 0 else "%d 处不一致" % bad))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--panel", default=None)
    ap.add_argument("--out", default=None)
    ap.add_argument("--run-id", default=None)
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    base = panel_dir(a.out, a.panel)
    rawdir = os.path.join(base, "raw")
    files = ([os.path.join(rawdir, a.run_id + ".json")] if a.run_id
             else sorted(glob.glob(os.path.join(rawdir, "*.json"))))
    if not files:
        sys.exit("无原始快照：%s" % rawdir)
    work = os.path.join(base, "_replay_work")
    rows = []
    for f in files:
        if not os.path.exists(f):
            print("跳过（不存在）", f)
            continue
        got = replay_one(f, work)
        rows += got
        print("replay %-12s %d 卡" % (os.path.basename(f), len(got)))
    out = os.path.join(base, "replayed_scores.csv")
    atomic_csv(out, FIELDS, [{k: ("" if r.get(k) is None else r.get(k, "")) for k in FIELDS} for r in rows])
    print("重放结果：%d 行 -> %s" % (len(rows), out))
    if a.check:
        check(base, rows)


if __name__ == "__main__":
    main()
