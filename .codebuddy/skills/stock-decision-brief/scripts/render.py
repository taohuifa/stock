# -*- coding: utf-8 -*-
"""渲染层：scored.json -> 个股结论卡 HTML（全内联、零 JS、红涨绿跌）。
产出：cards.html（独立可读）+ cards_fragment.html（嵌入晨报主报告用，含数据基准块与 8 张卡）。
用法：python render.py --scored scored.json --out DIR [--title 标题]
"""
import argparse, html, json, os

E = html.escape
RED, GRN, GRY = "#c62828", "#15803d", "#6b7280"
CCOL = {"看涨": RED, "看跌": GRN, "震荡": GRY, "休市": GRY}

CSS = """
.sdb{font-family:-apple-system,"PingFang SC","Microsoft YaHei",sans-serif;color:#1f2937;line-height:1.6}
.sdb .basis{border:1px solid #d6d3d1;border-left:4px solid #b45309;background:#fffbeb;border-radius:8px;padding:12px 16px;margin:0 0 18px}
.sdb .basis h3{margin:0 0 6px;font-size:15px;color:#92400e}
.sdb .basis table{border-collapse:collapse;width:100%;font-size:13px}
.sdb .basis td{padding:3px 8px;border-bottom:1px dashed #e7e5e4;vertical-align:top}
.sdb .basis td:first-child{white-space:nowrap;color:#78350f;font-weight:600;width:150px}
.sdb .sum{width:100%;border-collapse:collapse;font-size:13.5px;margin:0 0 18px}
.sdb .sum th,.sdb .sum td{border:1px solid #e5e7eb;padding:6px 8px;text-align:left}
.sdb .sum th{background:#f5f5f4}
.sdb .card{border:1px solid #e5e7eb;border-radius:10px;padding:14px 16px;margin:0 0 16px;background:#fff}
.sdb .hd{display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px}
.sdb .nm{font-size:17px;font-weight:700}.sdb .cd{color:#6b7280;font-size:12.5px;margin-left:6px}
.sdb .tg{color:#6b7280;font-size:12.5px;margin-left:8px}
.sdb .badge{font-weight:700;font-size:15px;padding:3px 12px;border-radius:16px;color:#fff}
.sdb .px{font-size:13px;color:#374151;margin:4px 0 8px}
.sdb .reason{background:#f9fafb;border-radius:6px;padding:8px 12px;font-size:13.5px;margin:6px 0 10px}
.sdb .ft{width:100%;border-collapse:collapse;font-size:12.5px}
.sdb .ft th,.sdb .ft td{border:1px solid #e5e7eb;padding:5px 7px;vertical-align:top;text-align:left}
.sdb .ft th{background:#f5f5f4;white-space:nowrap}
.sdb .ft td.n{text-align:center;white-space:nowrap;font-weight:700}
.sdb .meta{font-size:12.5px;color:#4b5563;margin-top:8px}
.sdb .meta b{color:#1f2937}
.sdb .model{font-size:12.5px;color:#4b5563;border-top:1px dashed #d6d3d1;margin-top:10px;padding-top:8px}
"""


def sc(s):
    col = RED if s > 0 else (GRN if s < 0 else GRY)
    return '<span style="color:%s">%+d</span>' % (col, s)


def chg(v):
    col = RED if v > 0 else (GRN if v < 0 else GRY)
    return '<span style="color:%s">%+.2f%%</span>' % (col, v)


def basis(d):
    cards = [c for c in d["cards"] if "error" not in c]
    hk = [c for c in cards if c["kind"] in ("hk", "bank")]
    us = [c for c in cards if c["kind"] not in ("hk", "bank")]
    hk_state = "收盘 final（16:00 收市、16:10 后定格）" if hk and all(c["final"] for c in hk) else "盘中快照（非收盘 final）"
    us_state = "收盘 final" if us and all(c["final"] for c in us) else "未收盘 / 部分未定格"
    sd = sorted(set(v for v in d["short_dates"].values() if v))
    rows = [
        ("取数时间", "%s（每次执行重新拉取，未沿用任何上一轮读数）" % d["fetched_at"]),
        ("港股行情 / 技术指标", "%s 交易日 · %s" % (hk[0]["quote_date"] if hk else "—", hk_state)),
        ("港股资金流（主力/散户）", "%s 全天累计%s" % (d.get("flow_date") or "—", "" if hk and all(c["final"] for c in hk) else "（盘中，非定值）")),
        ("官方卖空", "%s 全日（T−1：当日数据次一交易日公布）" % "、".join(sd)),
        ("个股南向持仓", "%s 记录（T+2 结算口径，对应约两个交易日前的成交）" % (d.get("south_date") or "—")),
        ("全市场南向净买", "%s" % ("%+.2f 亿港元（收盘定值）" % d["south_market"] if d.get("south_market") is not None else "未纳入（约 17:40 公布定值）")),
        ("美股行情 / 技术指标", "%s 交易日 · %s（美东下一交易日约 22:30 HKT 开盘）" % (us[0]["quote_date"] if us else "—", us_state)),
        ("结论对应的目标日", "港股：%s 收盘 vs %s 收盘；美股：%s 收盘 vs %s 收盘" % (
            hk[0]["target"] if hk else "—", hk[0]["quote_date"] if hk else "—", us[0]["target"] if us else "—", us[0]["quote_date"] if us else "—")),
    ]
    if d.get("gaps"):
        rows.append(("数据缺口", "；".join(d["gaps"]) + "（对应因子记 0 分、完整度 0）"))
    return '<div class="basis"><h3>数据基准：本报告基于以下时点的数据</h3><table>%s</table></div>' % "".join(
        "<tr><td>%s</td><td>%s</td></tr>" % (E(a), E(b)) for a, b in rows)


def summary(d):
    tr = []
    for c in d["cards"]:
        if "error" in c:
            tr.append("<tr><td>%s</td><td colspan=4>%s</td></tr>" % (E(c["name"]), E(c["error"]))); continue
        r = c["result"]
        tr.append('<tr><td>%s <span style="color:#6b7280">%s</span></td><td>%.2f（%s）</td><td style="color:%s;font-weight:700">%s</td><td>%d（%s）</td><td>%s</td></tr>' % (
            E(c["name"]), E(c["code"]), c["price"], chg(c["chg"]), CCOL[r["conclusion"]], r["conclusion"], r["confidence"], E(r["band"]), E(c["target"])))
    return '<table class="sum"><tr><th>标的</th><th>最新价（涨跌）</th><th>结论</th><th>置信度</th><th>目标日</th></tr>%s</table>' % "".join(tr)


def boundary(c):
    """阶段 1（2026-12-04，docs/10 §1.1）：把震荡带换算成「判定边界」，明确非预测、非目标价。

    只是把现行结论的命中判据用价格写出来，不新增方向判断、不参与打分与置信度；
    盘中快照必须标「非决策基准」，避免把分钟级读数当成 final 基准（docs/03 §4）。
    """
    p, kind = c.get("price"), c.get("kind", "")
    b = 0.5 if kind in ("bank", "usidx") else 1.0
    if not isinstance(p, (int, float)) or p <= 0:
        return '<div class="meta"><b>判定边界（非预测）：</b>基准价缺失，本期不换算。</div>'
    stamp = "收盘 final" if c.get("final") else "盘中快照（非决策基准）"
    return ('<div class="meta"><b>判定边界（非预测）：</b>以%s %.2f 为基准，%s 收盘落在 '
            '<b>%.2f — %.2f</b>（±%.1f%%）内即判震荡，突破上沿／跌破下沿才分别对应看涨／看跌；'
            '这是结论成立的判定带，<b>不是目标价、不是预期股价</b>，也不参与打分与置信度。</div>') % (
                stamp, p, E(c["target"]), p * (1 - b / 100.0), p * (1 + b / 100.0), b)


def target(c):
    """阶段 2-lite（2026-12-08，docs/10 §1.2）：把方向结论写成可核验的「目标价」。

    口径：只由震荡带上下沿（§1.1 同源判据）与日级技术位（BOLL / MA / 前收 / 日内高低）给出，
    不由置信度折算幅度、不产出点估计收益、不混用卖方目标价；不参与打分与置信度。
    """
    p, kind, r = c.get("price"), c.get("kind", ""), c["result"]
    b = 0.5 if kind in ("bank", "usidx") else 1.0
    if not isinstance(p, (int, float)) or p <= 0:
        return '<div class="meta"><b>结论对应价位（目标价）：</b>基准价缺失，本期不给目标价。</div>'
    up, dn = p * (1 + b / 100.0), p * (1 - b / 100.0)
    concl = r["conclusion"]
    lv = c.get("levels") or {"support": [], "resist": []}
    sup, res = lv.get("support") or [], lv.get("resist") or []
    if concl == "看涨":
        aim = "≥ %.2f" % up
        why = "震荡带上沿，收盘突破即兑现看涨"
        cand = [v for v, _ in res if v > p]
        ref = "压力 %.2f（%s）" % (min(cand), next(n for v, n in res if v == min(cand))) if cand else "本期无有效压力位"
    elif concl == "看跌":
        aim = "≤ %.2f" % dn
        why = "震荡带下沿，收盘跌破即兑现看跌"
        cand = [v for v, _ in sup if v < p]
        ref = "支撑 %.2f（%s）" % (max(cand), next(n for v, n in sup if v == max(cand))) if cand else "本期无有效支撑位"
    else:
        aim = "%.2f — %.2f" % (dn, up)
        why = "收盘落在带内即兑现震荡"
        ref = "支撑 %s ／ 压力 %s" % (
            "%.2f（%s）" % (sup[0][0], sup[0][1]) if sup else "—",
            "%.2f（%s）" % (res[0][0], res[0][1]) if res else "—")
    stamp = "收盘 final" if c.get("final") else "盘中快照（非决策基准）"
    return ('<div class="meta"><b>结论对应价位（目标价）：</b>结论 %s → %s 收盘目标 <b>%s</b>（%s）；'
            '基准 %s %.2f（±%.1f%%）；技术参考位 %s。目标价来自日级判据与技术位，'
            '不是由置信度折算的点估计、不是卖方目标价，也不参与打分与置信度。</div>') % (
                E(concl), E(c["target"]), aim, E(why), stamp, p, b, E(ref))


def target_table(d):
    """开盘前扫读：8 只标的「涨跌结论 → 目标价」一览表（纯展示，不新增结论）。"""
    rows = []
    for c in d["cards"]:
        if "error" in c:
            continue
        p, kind, r = c.get("price"), c.get("kind", ""), c["result"]
        b = 0.5 if kind in ("bank", "usidx") else 1.0
        up, dn = p * (1 + b / 100.0), p * (1 - b / 100.0)
        concl = r["conclusion"]
        aim = ("≥ %.2f" % up) if concl == "看涨" else (("≤ %.2f" % dn) if concl == "看跌" else ("%.2f — %.2f" % (dn, up)))
        lv = c.get("levels") or {}
        sup, res = lv.get("support") or [], lv.get("resist") or []
        ref = ("压力 %.2f" % min([v for v, _ in res if v > p])) if (concl == "看涨" and any(v > p for v, _ in res)) else (
              ("支撑 %.2f" % max([v for v, _ in sup if v < p])) if (concl == "看跌" and any(v < p for v, _ in sup)) else (
              ("%.2f / %.2f" % (sup[0][0], res[0][0])) if (sup and res) else "—"))
        rows.append('<tr><td>%s <span style="color:#6b7280">%s</span></td><td style="color:%s;font-weight:700">%s</td>'
                    '<td>%d（%s）</td><td>%.2f</td><td><b>%s</b></td><td>%s</td><td>%s</td></tr>' % (
                        E(c["name"]), E(c["code"]), CCOL[concl], E(concl), r["confidence"], E(r["band"]),
                        p, aim, ref, E(c["target"])))
    return ('<h2>结论 → 目标价一览（开盘前扫读）</h2>'
            '<table class="sum"><tr><th>标的</th><th>结论</th><th>置信度</th><th>基准价</th>'
            '<th>目标价（次日收盘）</th><th>技术参考位</th><th>目标日</th></tr>__ROWS__</table>'
            '<div class="model">目标价口径：由震荡带（指数与汇丰 ±0.5%、其余个股 ±1.0%）换算的方向兑现价与日级技术位给出；'
            '看涨＝收盘需站上上沿、看跌＝收盘需跌破下沿、震荡＝收盘落在带内。'
            '这是结论成立的价格判据，不是由置信度折算的点估计、不是收益预测、不是卖方目标价；'
            '盘中快照一律标注非决策基准，不参与打分与置信度。详见个股卡「结论对应价位（目标价）」。</div>').replace("__ROWS__", "".join(rows))


def card(c):
    if "error" in c:
        return '<div class="card"><div class="nm">%s</div><p>%s</p></div>' % (E(c["name"]), E(c["error"]))
    r, w, nm = c["result"], c["weights"], c["names"]
    rows = "".join(
        '<tr><td>%s %s</td><td>%s</td><td>%s</td><td class="n">%s</td><td class="n">%d%%</td><td class="n">%s</td></tr>' % (
            k, E(nm[k]), E(f["reading"]), E(f["signal"]), sc(f["score"]), round(w[k] * 100), ("%.1f" % f["c"]).rstrip("0").rstrip(".") if f["c"] not in (0, 1) else "%d" % f["c"])
        for k, f in c["factors"].items())
    lv = c["levels"]
    lvl = "支撑 %s ｜ 压力 %s" % ("／".join("%.2f（%s）" % (v, n) for v, n in lv["support"]) or "—",
                                "／".join("%.2f（%s）" % (v, n) for v, n in lv["resist"]) or "—")
    disc = r.get("disc_why") or ("；".join(r.get("cap_why", [])) or "无")
    if r.get("calib_enabled") and r.get("p_up") is not None:
        cmeta = ('<div class="meta"><b>校准概率：</b>看涨 %.0f%% ／ 震荡 %.0f%% ／ 看跌 %.0f%%；'
                 '校准样本 %d，Brier %s、ECE %s；与结论%s</div>') % (
                     100 * r["p_up"], 100 * r["p_flat"], 100 * r["p_down"], r.get("n_samples", 0),
                     r.get("brier") if r.get("brier") is not None else "—",
                     r.get("ece") if r.get("ece") is not None else "—",
                     "一致" if r.get("calib_agreement") == 1 else "分歧（影子模式，方向结论未改）")
    else:
        cmeta = ('<div class="meta"><b>校准状态：</b>冷启动未启用（历史标注样本不足）；置信度为证据强度、'
                 '<b>不是命中概率</b>。每期评分明细与次日实况已写入训练面板，样本达标后自动启用。</div>')
    return (
        '<div class="card" data-code="%s" data-conclusion="%s" data-confidence="%d">'
        '<div class="hd"><div><span class="nm">%s</span><span class="cd">%s</span><span class="tg">%s</span></div>'
        '<span class="badge" style="background:%s">结论：%s · 置信度 %d（%s）</span></div>'
        '<div class="px">%s：%.2f（%s）｜ 结论针对 <b>%s</b> 收盘</div>'
        '<div class="reason"><b>判断理由：</b>%s</div>'
        '<table class="ft"><tr><th>因子</th><th>本期读数（时点口径）</th><th>信号与下一交易日含义</th><th>得分</th><th>权重</th><th>完整度</th></tr>%s</table>'
        '<div class="meta"><b>关键价位：</b>%s</div>'
        '%s%s'
        '<div class="meta"><b>中期观点（数周）：</b>%s——%s</div>'
        '<div class="meta"><b>计算：</b>合成分 S=%+.2f（≥+0.25 看涨 / ≤−0.25 看跌）；同向因子权重占比 A=%.2f（一致闸 ≥0.60，仅作披露）；数据完整度 C=%.2f；置信度基数 %.0f；风险折扣 ×%.2f（%s）；口径：%s</div>'
        '%s'
        '</div>') % (
        E(c["code"]), E(r["conclusion"]), r["confidence"], E(c["name"]), E(c["code"]), E(c["tag"]),
        CCOL[r["conclusion"]], r["conclusion"], r["confidence"], E(r["band"]),
        E(c["base"]), c["price"], chg(c["chg"]), E(c["target"]),
        E(c["reason"]), rows, E(lvl), boundary(c), target(c), E(c["mid"][0]), E(c["mid"][1]),
        r["S"], r["A"], r["C"], r["raw"], r["discount"], E(disc), E(r["confidence_semantics"]), cmeta)


MODEL = ('<div class="model"><b>模型说明：</b>六因子各按判据打 −2~+2 分，加权得合成分 S；S 与同向一致率 A 同时过闸才判看涨/看跌，否则判震荡。'
         '冷启动置信度＝100×(0.7×方向强度 + 0.3×数据完整度)×风险折扣（盘中数据 ×0.85、大幅波动 ×0.90、重大事件 ×0.80、震荡结论 ×0.92），'
         '此值是<b>证据强度，不是命中概率</b>；因子一致度不再重复计权、震荡结论不再反向加分、风险折扣改为连续的乘性因子。'
         '历史标注样本达标后启用有序 logit 事后校准，输出三分类校准概率，置信度切换为「概率锐度 × 校准质量 × 数据可得性」；'
         '校准概率与结论暂以影子模式并存，分歧只提示、不改方向。每期评分明细与次日实况写入训练面板。'
         '≥75 高 / 55–74 中 / 40–54 低 / &lt;40 信号不足（强制震荡）。分钟级委比、量比瞬时值不进任何因子。'
         '震荡带：指数与汇丰 ±0.5%、其余个股 ±1.0%；个股卡「判定边界」只是把这条命中判据换算成价格上下沿，'
         '判定边界本身不是目标价、不是预期股价，盘中快照一律标注非决策基准；「结论对应价位（目标价）」另按 `10` §1.2 '
         '由方向兑现价与日级技术位给出，不由置信度折算幅度。模型打分结论，非投资建议。</div>')
MODEL = MODEL.replace('另按 `10` §1.2 ', '另按现行规范 ')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scored", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--title", default=None)
    a = ap.parse_args()
    d = json.load(open(a.scored, encoding="utf-8"))
    frag = '<div class="sdb">%s<h2>个股结论一览</h2>%s%s<h2>个股结论卡</h2>%s%s</div>' % (
        basis(d), summary(d), target_table(d), "".join(card(c) for c in d["cards"]), MODEL)
    title = a.title or "个股结论卡 · 数据取于 %s" % d["fetched_at"]
    page = ('<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>%s</title><style>body{margin:0;background:#f5f5f4}.wrap{max-width:1080px;margin:0 auto;padding:20px 18px}'
            'h1{font-size:21px;margin:0 0 12px}h2{font-size:17px;margin:18px 0 10px}%s</style></head>'
            '<body><div class="wrap"><h1>%s</h1>%s</div></body></html>') % (E(title), CSS, E(title), frag)
    os.makedirs(a.out, exist_ok=True)
    open(os.path.join(a.out, "cards.html"), "w", encoding="utf-8").write(page)
    open(os.path.join(a.out, "cards_fragment.html"), "w", encoding="utf-8").write("<style>%s</style>%s" % (CSS, frag))
    print("render ->", os.path.join(a.out, "cards.html"), len(page), "bytes")


if __name__ == "__main__":
    main()
