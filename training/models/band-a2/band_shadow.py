# -*- coding: utf-8 -*-
"""次日涨幅区间 · 影子模式（口径 A2：滚动 120 交易日 change_pct 经验分位数）

设计纪律：
  - 只读历史日 K，输出独立字段；不改 docs/10、不改 score.py / config.json、不改任何已交付 HTML。
  - 标签 = 接口 change_pct（个股）；指数无 change_pct 字段且不除权，用 last 相邻比值。
  - 区间只用 as_of 及之前的数据（无前视）；实际值在目标日 final 后回填。
  - 影子日志写本模型目录 shadow_band_log.csv（新建派生表，不覆盖任何现有文件）。
用法：
  python band_shadow.py --run-id shadow1211            # 出当期区间 + 写影子日志
  python band_shadow.py --run-id shadow1211 --backfill # 目标日 final 后回填实际值
  python band_shadow.py --backtest                     # 只跑回溯覆盖率（不写日志）
"""
import io, os, csv, math, sys, argparse, datetime

HERE = os.path.dirname(os.path.abspath(__file__))
TMP = r"J:\temp\stock\training\models\shared-inputs\kline"
SEED = HERE
LOG = os.path.join(HERE, "shadow_band_log.csv")
WINDOW = 120          # A2 口径
TOL = 0.02            # change_pct 与 last 比值的一致性容差（pct）
NOMINAL = 0.80

# code, name, kind, 数据源
TARGETS = [
    ("hk02513", "智谱", "hk", "cli"),
    ("hk00100", "MINIMAX-W", "hk", "cli"),
    ("hk01810", "小米集团-W", "hk", "cli"),
    ("hk00700", "腾讯控股", "hk", "cli"),
    ("hk00005", "汇丰控股", "bank", "cli"),
    ("usIXIC", "纳斯达克综合指数", "usidx", "seed"),
    ("usNVDA", "英伟达", "us", "cli"),
    ("usGOOGL", "谷歌-A", "us", "cli"),
]

FIELDS = ["run_id", "code", "name", "kind", "as_of", "target", "win_start", "win_end",
          "n_win", "p10", "p90", "width", "label_src", "n_dropped", "actual_chg",
          "covered", "filled_at", "notes"]


def load_cli(code):
    p = os.path.join(TMP, code + "_nofq.md")
    if not os.path.exists(p):
        return None, "无本地日 K 文件"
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
                rows.append(dict(date=c[0], last=float(c[2]), chg=float(c[8]),
                                 last_prev=None))
            except ValueError:
                continue
    rows.sort(key=lambda r: r["date"])
    return rows, "cli change_pct"


def load_seed(code):
    p = os.path.join(SEED, code + "_seed.csv")
    if not os.path.exists(p):
        return None, "无种子文件"
    rows = []
    with io.open(p, encoding="utf-8") as f:
        for i, ln in enumerate(f):
            ln = ln.strip()
            if not ln or i == 0:
                continue
            a, b = ln.split(",")
            rows.append(dict(date=a, last=float(b), chg=None, last_prev=None))
    rows.sort(key=lambda r: r["date"])
    for i in range(1, len(rows)):
        rows[i]["chg"] = (rows[i]["last"] / rows[i - 1]["last"] - 1) * 100
    return rows, "seed last 比值(指数不除权)"


def consistency(rows):
    """个股：change_pct 与 last 相邻比值偏离 >= TOL 的日期剔除。返回(保留序列, 剔除数, 样例)。"""
    keep, dropped, samples = [], 0, []
    for i in range(1, len(rows)):
        if rows[i - 1]["last"] <= 0:
            dropped += 1
            continue
        calc = (rows[i]["last"] / rows[i - 1]["last"] - 1) * 100
        d = abs(calc - rows[i]["chg"])
        if d >= TOL:
            dropped += 1
            samples.append((rows[i]["date"], calc, rows[i]["chg"], d))
            continue
        keep.append(rows[i])
    return keep, dropped, samples


def quantile(sx, q):
    n = len(sx)
    pos = q * (n - 1)
    lo = int(math.floor(pos))
    hi = min(lo + 1, n - 1)
    f = pos - lo
    return sx[lo] * (1 - f) + sx[hi] * f


def mean(xs):
    return sum(xs) / len(xs) if xs else float("nan")


def prepare(code, kind, src):
    rows, src_desc = (load_cli(code) if src == "cli" else load_seed(code))
    if not rows:
        return None, src_desc, 0, []
    if src == "cli":
        keep, dropped, samples = consistency(rows)
    else:
        keep, dropped, samples = rows[1:], 0, []
    return keep, src_desc, dropped, samples


def backtest(keep):
    """回溯：对 t >= WINDOW，用 [t-WINDOW, t) 的分位数出区间，检查 r[t] 是否落入。"""
    rr = [r["chg"] for r in keep]
    n = len(rr)
    hits, widths = [], []
    for t in range(WINDOW, n):
        win = sorted(rr[t - WINDOW:t])
        lo, hi = quantile(win, 0.10), quantile(win, 0.90)
        hits.append(1.0 if lo <= rr[t] <= hi else 0.0)
        widths.append(hi - lo)
    if not hits:
        return None
    # 近 60 日滚动覆盖率（看稳定性）
    recent = hits[-60:] if len(hits) >= 60 else hits
    return dict(n=len(hits), cov=mean(hits), width=mean(widths),
                cov_recent=mean(recent),
                p10=quantile(sorted(rr[-WINDOW:]), 0.10),
                p90=quantile(sorted(rr[-WINDOW:]), 0.90))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-id", default="")
    ap.add_argument("--backfill", action="store_true")
    ap.add_argument("--backtest", action="store_true")
    ap.add_argument("--as-of", default="")
    ap.add_argument("--target", default="")
    a = ap.parse_args()

    print("=" * 112)
    print("次日涨幅区间 · 影子模式（口径 A2：滚动 %d 交易日 change_pct 经验分位数，名义覆盖率 %.0f%%）"
          % (WINDOW, NOMINAL * 100))
    print("=" * 112)

    prepared = {}
    print("%-16s %6s %10s %10s %8s %8s %8s %8s %8s %10s" % (
        "标的", "n", "起", "止", "P10", "P90", "宽度", "回溯覆盖", "近60日", "剔除"))
    for code, name, kind, src in TARGETS:
        keep, src_desc, dropped, samples = prepare(code, kind, src)
        if not keep:
            print("%-16s  %s" % (name, src_desc))
            continue
        bt = backtest(keep)
        if not bt:
            print("%-16s 样本不足（需 > %d 条，现有 %d）" % (name, WINDOW, len(keep)))
            continue
        prepared[code] = dict(name=name, kind=kind, keep=keep, src=src_desc,
                              dropped=dropped, bt=bt)
        print("%-16s %6d %10s %10s %8.3f %8.3f %8.3f %7.1f%% %7.1f%% %10d" % (
            name, len(keep), keep[0]["date"], keep[-1]["date"],
            bt["p10"], bt["p90"], bt["p90"] - bt["p10"],
            bt["cov"] * 100, bt["cov_recent"] * 100, dropped))
        if samples:
            s = samples[0]
            print("    └ 剔除样例 %s：last 比值 %.3f%% vs change_pct %.3f%%（差 %.3f，拆股/除净）"
                  % (s[0], s[1], s[2], s[3]))

    if a.backtest:
        print()
        print("回溯汇总：平均覆盖率 %.1f%%（名义 %.0f%%），平均宽度 %.3f pct"
              % (mean([p["bt"]["cov"] for p in prepared.values()]) * 100, NOMINAL * 100,
                 mean([p["bt"]["width"] for p in prepared.values()])))
        return

    if not a.run_id:
        print()
        print("（未给 --run-id，仅做回溯，不写影子日志）")
        return

    as_of = a.as_of or max(p["keep"][-1]["date"] for p in prepared.values())
    print()
    print("as_of = %s（最后一根完整日 K）" % as_of)
    print("-" * 112)

    rows_out = []
    for code, p in prepared.items():
        keep = [r for r in p["keep"] if r["date"] <= as_of]
        if len(keep) < WINDOW:
            print("%-16s as_of 前样本不足（%d < %d），本轮不出区间" % (p["name"], len(keep), WINDOW))
            continue
        win = sorted(r["chg"] for r in keep[-WINDOW:])
        p10, p90 = quantile(win, 0.10), quantile(win, 0.90)
        target = a.target or ""
        rows_out.append(dict(run_id=a.run_id, code=code, name=p["name"], kind=p["kind"],
                             as_of=as_of, target=target,
                             win_start=keep[-WINDOW]["date"], win_end=keep[-1]["date"],
                             n_win=WINDOW, p10="%.4f" % p10, p90="%.4f" % p90,
                             width="%.4f" % (p90 - p10), label_src=p["src"],
                             n_dropped=p["dropped"], actual_chg="", covered="",
                             filled_at="", notes=""))
        print("%-16s 区间 [%+7.3f%%, %+7.3f%%]  宽度 %.3f pct  窗口 %s ~ %s"
              % (p["name"], p10, p90, p90 - p10, keep[-WINDOW]["date"], keep[-1]["date"]))

    if a.backfill:
        print()
        print("回填模式：按 (code, target) 用本地最新 change_pct 填 actual_chg 与 covered")
        if not os.path.exists(LOG):
            print("影子日志不存在，先跑一次 --run-id")
            return
        with io.open(LOG, encoding="utf-8-sig", newline="") as f:
            old = list(csv.DictReader(f))
        idx = {(r["code"], r["target"]): r for r in old}
        filled = 0
        for r in rows_out:
            key = (r["code"], r["target"])
            if key not in idx:
                continue
            p = prepared.get(r["code"])
            if not p:
                continue
            hit = [x for x in p["keep"] if x["date"] == r["target"]]
            if not hit:
                continue
            act = hit[0]["chg"]
            lo, hi = float(idx[key]["p10"]), float(idx[key]["p90"])
            idx[key]["actual_chg"] = "%.4f" % act
            idx[key]["covered"] = "1" if lo <= act <= hi else "0"
            idx[key]["filled_at"] = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
            filled += 1
        with io.open(LOG, "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=FIELDS)
            w.writeheader()
            for r in old:
                w.writerow(r)
        print("已回填 %d 条" % filled)
        return

    exists = os.path.exists(LOG)
    mode = "a" if exists else "w"
    with io.open(LOG, mode, encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        if not exists:
            w.writeheader()
        for r in rows_out:
            w.writerow(r)
    print()
    print("已写入影子日志 %s（%s，%d 条）" % (LOG, "追加" if exists else "新建", len(rows_out)))


if __name__ == "__main__":
    main()
