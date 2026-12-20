# -*- coding: utf-8 -*-
"""市场周期标签 · 影子模式（docs/13 §5 ①；只读观察，不进结论链）。

每期产出：
  <out>/cycle_tag.json            完整读数（可复算）
  <out>/cycle_tag_fragment.html   可嵌入补充说明的零结论片段
  <panel>/cycle_tag_log.csv       影子台账，按 (date, code) 幂等覆盖

设计边界（不得越线）：
  - 不改 score.py / config.json / docs/10 的权重、阈值、两道闸、置信度公式
  - 不进主报告结论链，不参与任何方向判定 / 评分 / 风险封顶
  - 只对港股三指数打标；美股不启用反转档，不采集、不作缺口、不以其他口径替代
  - 同日多次触发只记 1 期（按唯一交易日计），影子门槛 >= 20 期

用法：python cycle_tag.py --out DIR [--panel DIR] [--limit 260]
"""
import argparse, csv, datetime as dt, io, json, os
from concurrent.futures import ThreadPoolExecutor

import fetch

HERE = os.path.dirname(os.path.abspath(__file__))
HKT = dt.timezone(dt.timedelta(hours=8))
HK = [("hkHSI", "恒生指数"), ("hkHSTECH", "恒生科技"), ("hkHSCEI", "国企指数")]
ALL = HK
SHADOW_PERIODS = 20
COLS = ["date", "run_at", "period", "code", "name", "last_date", "last_close",
        "ret_10", "ret_10_pctile", "rsi14", "tag", "provisional"]
US_NOTE = ("按评估结论，港股为反转、纳指为动量，美股不启用反转档；"
           "本地日 K 通道对美股指数仅返回单根异常值、同名代码会错命中个股，"
           "故本项不采集美股读数、不作缺口、不以其他口径替代。")


def workspace_of(out):
    p = os.path.abspath(out)
    for _ in range(3):
        p = os.path.dirname(p)
    return p


def closes_of(txt):
    rs = [r for r in fetch.rows(txt) if r.get("date") and fetch.num(r.get("last")) is not None]
    rs.sort(key=lambda r: r["date"])
    return [(r["date"], fetch.num(r["last"])) for r in rs]


def wilder_rsi(cs, n=14):
    if len(cs) < n + 1:
        return None
    up, dn = [], []
    for i in range(1, len(cs)):
        d = cs[i] - cs[i - 1]
        up.append(max(d, 0.0))
        dn.append(max(-d, 0.0))
    g, l = sum(up[:n]) / n, sum(dn[:n]) / n
    for i in range(n, len(up)):
        g = (g * (n - 1) + up[i]) / n
        l = (l * (n - 1) + dn[i]) / n
    if l == 0:
        return 100.0 if g > 0 else 50.0
    return 100.0 - 100.0 / (1.0 + g / l)


def ret10_pctile(cs, window=250):
    if len(cs) < 11:
        return None, None
    hist = [cs[i] / cs[i - 10] - 1.0 for i in range(10, len(cs))][-window:]
    cur = hist[-1]
    pct = 100.0 * sum(1 for x in hist if x <= cur) / len(hist)
    return cur * 100.0, pct


def tag_of(pct, rsi):
    if pct is None or rsi is None:
        return "数据不足"
    if pct >= 80 and rsi > 70:
        return "过热"
    if pct <= 20 and rsi < 30:
        return "超卖修复"
    return "中性"


def collect(limit, today):
    jobs = {c: ["kline", c, "--period", "day", "--limit", str(limit), "--fq", "nofq"] for c, _ in ALL}
    with ThreadPoolExecutor(max_workers=4) as ex:
        res = dict(zip(jobs, ex.map(fetch.run, jobs.values())))
    out = {}
    for code, name in ALL:
        pairs = closes_of(res[code])
        cs = [p[1] for p in pairs]
        r10, pct = ret10_pctile(cs)
        rsi = wilder_rsi(cs)
        last_date = pairs[-1][0] if pairs else None
        out[code] = {
            "name": name, "market": "港股",
            "last_date": last_date, "last_close": cs[-1] if cs else None,
            "bars": len(cs), "ret_10": r10, "ret_10_pctile": pct, "rsi14": rsi,
            "tag": tag_of(pct, rsi),
            "provisional": bool(last_date == today),
        }
    return out


def write_log(path, rec, run_at):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    rows = []
    if os.path.exists(path):
        with io.open(path, encoding="utf-8-sig", newline="") as f:
            rows = [r for r in csv.DictReader(f) if r.get("date") != rec["date"]]
    for code, d in rec["indices"].items():
        rows.append({
            "date": rec["date"], "run_at": run_at, "period": "", "code": code,
            "name": d["name"], "last_date": d["last_date"] or "",
            "last_close": "%.4f" % d["last_close"] if d["last_close"] is not None else "",
            "ret_10": "%.4f" % d["ret_10"] if d["ret_10"] is not None else "",
            "ret_10_pctile": "%.2f" % d["ret_10_pctile"] if d["ret_10_pctile"] is not None else "",
            "rsi14": "%.2f" % d["rsi14"] if d["rsi14"] is not None else "",
            "tag": d["tag"], "provisional": "1" if d["provisional"] else "0",
        })
    dates = sorted({r["date"] for r in rows})
    period = dates.index(rec["date"]) + 1
    for r in rows:
        if r["date"] == rec["date"]:
            r["period"] = str(period)
    with io.open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLS)
        w.writeheader()
        w.writerows(rows)
    return period, len(dates)


def fmt(v, unit="", nd=2):
    return ("%.*f%s" % (nd, v, unit)) if v is not None else "数据不足"


def fragment(rec, period, total):
    rows = []
    for code, _ in ALL:
        d = rec["indices"][code]
        rows.append(
            "<b>%s</b>（%s，末根 %s）：近 10 日涨跌 %s、近 1 年分位 %s、RSI14 %s → 标签「%s」"
            % (d["name"], code, d["last_date"] or "无", fmt(d["ret_10"], "%", 2),
               fmt(d["ret_10_pctile"], "%", 1), fmt(d["rsi14"], "", 1), d["tag"]))
    return (
        '<div class="card"><h3>市场周期标签（影子模式 %d/%d · 只看不改）</h3>'
        '<div class="kpi"><b>状态与边界</b>：本项为老大批准的市场周期标签影子模式，第 %d / %d 期。标签只在补充说明记录读数，'
        '不进主报告结论链、不参与任何方向判定与评分、不触发任何风险封顶；现行打分规范与打分脚本未改，'
        '「F4 连续化」与「资金推力衰减」两项候选指标仍未实施。</div>'
        '<div class="kpi"><b>判据</b>：近 1 年（%d 根日 K，不复权）计算近 10 日涨跌幅及其历史分位，'
        'RSI14 采用 Wilder 平滑。港股：分位 ≥80%% 且 RSI14 &gt; 70 → 「过热」；分位 ≤20%% 且 RSI14 &lt; 30 → 「超卖修复」；'
        '其余「中性」。本项只对港股三指数打标：%s</div>'
        '<div class="kpi"><b>本期读数</b>（取数 %s）：%s。当日日 K 尚未经收盘定值校验，'
        '读数仅作影子记录，不参与任何判定；同日再次触发以最后一次读数刷新台账。</div>'
        '<div class="kpi"><b>台账与门槛</b>：每期按唯一交易日追加只读观察记录（同日多次触发只记 1 期，按当日最终读数刷新），'
        '累计 ≥%d 期后再评估是否进入中期观点 / 风险封顶层。本期不产生任何方向判断，不复述主报告任何卡片内容。'
        '数据来源：结构化日 K 行情接口；统计口径与评估依据见工作区周期评估文档。</div>'
        '</div>'
        % (period, total, period, total, rec["limit"], US_NOTE, rec["generated_at"],
           "；".join(rows), total))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--panel", default=None)
    ap.add_argument("--limit", type=int, default=260)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    now = dt.datetime.now(HKT)
    today = now.strftime("%Y-%m-%d")
    run_at = now.strftime("%Y-%m-%d %H:%M:%S HKT")
    indices = collect(a.limit, today)
    panel = a.panel or os.path.join(workspace_of(a.out), "training")
    log = os.path.join(panel, "cycle_tag_log.csv")
    rec = {"date": today, "generated_at": run_at, "limit": a.limit, "indices": indices,
           "method": "ret_10 近1年分位 + Wilder RSI14；仅港股三指数打标、美股不启用反转档；只读影子模式",
           "us_note": US_NOTE, "shadow_periods": SHADOW_PERIODS}
    period, n_dates = write_log(log, rec, run_at)
    rec["period"], rec["shadow_dates"] = period, n_dates
    pj = os.path.join(a.out, "cycle_tag.json")
    json.dump(rec, io.open(pj, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    frag = fragment(rec, period, SHADOW_PERIODS)
    pf = os.path.join(a.out, "cycle_tag_fragment.html")
    io.open(pf, "w", encoding="utf-8").write(frag)
    print("cycle_tag ->", pj)
    print("fragment  ->", pf)
    print("shadow log->", log, "| 影子 %d/%d 期（%d 个唯一交易日）" % (period, SHADOW_PERIODS, n_dates))
    for code, _ in ALL:
        d = indices[code]
        print("  %-10s ret10 %s 分位 %s RSI14 %s -> %s%s" % (
            code, fmt(d["ret_10"], "%"), fmt(d["ret_10_pctile"], "%", 1), fmt(d["rsi14"], "", 1),
            d["tag"], " (当日日K未校验)" if d["provisional"] else ""))


if __name__ == "__main__":
    main()
