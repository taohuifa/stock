# -*- coding: utf-8 -*-
"""打分层：snapshot.json -> scored.json。规则见 docs/10-signal-scoring.md，阈值见 config.json。

每个因子输出 {score, c, reading, signal}：
  reading = 本期读数（带时点口径）
  signal  = 信号解读 + 对下一交易日的含义（理由句直接由它拼装）
用法：python score.py --snap snapshot.json --out scored.json
      [--south-market -96.27] [--catalyst CODE:+1:理由] [--event CODE:理由] [--halt CODE]
"""
import argparse, datetime as dt, json, math, os

HERE = os.path.dirname(os.path.abspath(__file__))
HKT = dt.timezone(dt.timedelta(hours=8))
CFG = json.load(open(os.path.join(HERE, "config.json"), encoding="utf-8"))
T = CFG["thresholds"]
try:
    CALIB = json.load(open(os.path.join(HERE, "calibration.json"), encoding="utf-8"))
except Exception:
    CALIB = {"enabled": False, "method": "identity_cold_start", "n_samples": 0,
             "ece": None, "brier": None, "beta": 2.0, "tau0": -0.5, "tau1": 0.5}


def calib_probs(S):
    """A 路线：有序 logit 把合成分 S 映射为 P(看跌/震荡/看涨)。冷启动返回 None。"""
    if not CALIB.get("enabled"):
        return None
    def sg(z):
        return 1.0 / (1.0 + math.exp(-max(-60.0, min(60.0, z))))
    q0 = sg(CALIB["tau0"] - CALIB["beta"] * S)
    q1 = sg(CALIB["tau1"] - CALIB["beta"] * S)
    pd, pf, pu = q0, max(0.0, q1 - q0), max(0.0, 1.0 - q1)
    tot = pd + pf + pu
    return {"p_up": pu / tot, "p_flat": pf / tot, "p_down": pd / tot} if tot > 0 else None


def clamp(x, lo=-2, hi=2):
    return max(lo, min(hi, x))


def yi(v):  # 亿
    return "%+.2f 亿" % (v / 1e8)


def pct(v, nd=2):
    return "%+.*f%%" % (nd, v)


def parse_hhmm(s):
    h, m = s.split(":")
    return int(h), int(m)


# ---------------- 时点判定 ----------------
def hk_final(qdate, now):
    h, m = parse_hhmm(CFG["time"]["hk_final_after"])
    d = dt.datetime.strptime(qdate, "%Y-%m-%d").replace(tzinfo=HKT)
    return now >= d.replace(hour=h, minute=m)


def us_final(qdate, now):
    h, m = parse_hhmm(CFG["time"]["us_final_after_next_day"])
    d = dt.datetime.strptime(qdate, "%Y-%m-%d").replace(tzinfo=HKT) + dt.timedelta(days=1)
    return now >= d.replace(hour=h, minute=m)


def next_weekday(dstr, skip=()):
    d = dt.datetime.strptime(dstr, "%Y-%m-%d").date()
    while True:
        d += dt.timedelta(days=1)
        if d.weekday() < 5 and d.isoformat() not in skip:
            return d.isoformat()


# ---------------- 因子 ----------------
def f1_price(q, b, bench_name, final):
    t = T["F1"]
    chg, bchg = q["change_percent"], b["change_percent"] if b else 0.0
    rel = chg - bchg
    hi, lo, px, op, pc = q["high"], q["low"], q["price"], q["open"], q["prev_close"]
    pos = (px - lo) / (hi - lo) if hi and hi > lo else 0.5
    give = (op - px) / pc * 100 if op > px and op > pc else 0.0
    if chg <= -t["strong_chg"] and rel <= -t["strong_rel"] and pos <= t["lo_pos"]:
        s = -2
    elif chg >= t["strong_chg"] and rel >= t["strong_rel"] and pos >= t["hi_pos"]:
        s = 2
    elif abs(chg) < t["flat_chg"]:
        s = 0
    elif chg > 0 and pos >= 0.5:
        s = 1
    elif chg < 0 and pos < 0.5:
        s = -1
    else:
        s = 0
    if give >= t["giveback"]:
        s = min(s, -1)
    tag = "收盘 final" if final else "盘中快照"
    vr = q.get("volume_ratio") or 0
    vol = "放量" if vr >= 1.2 else ("缩量" if vr and vr < 0.8 else "")
    reading = "%s %.2f（%s），%s %s，跑%s %.2fpp；收在日内区间 %d%% 位置（低 %.2f／高 %.2f）；量比 %.2f%s" % (
        tag, px, pct(chg), bench_name, pct(bchg), "赢" if rel >= 0 else "输", abs(rel), round(pos * 100), lo, hi, vr,
        "；高开 %.2f 回吐 %.1f%%" % (op, give) if give > 0 else "")
    sig = {
        -2: vol + "大跌且收在全天低位、跑输基准，尾盘无承接，空头控盘 → 下一交易日开盘大概率延续弱势",
        -1: "收跌且收在区间下半" + ("、高开大幅回吐（追高资金被套）" if give >= t["giveback"] else "") + " → 下一交易日偏弱，反弹需先收复前收",
        0: "涨跌幅小或信号互斥 → 价格结构对方向无明显指向",
        1: vol + "收涨且收在区间上半，买盘有承接 → 下一交易日偏强",
        2: vol + "强势收涨、跑赢基准且收在全天高位 → 下一交易日大概率延续强势",
    }[s]
    return s, reading, sig, {"rel": rel, "pos": pos, "give": give}


def f2_flow(fl, amount, final):
    t = T["F2"]
    if not fl or not amount:
        return 0, "资金流数据缺失", "无数据 → 不计分", 0.0
    main, ret = fl["MainNetFlow"], fl["RetailNetFlow"]
    mr, tr = main / amount * 100, (main + ret) / amount * 100
    if mr <= -t["strong"] or (main < 0 and ret < 0 and tr <= -t["strong"]):
        s = -2
    elif mr >= t["strong"] and ret > 0:
        s = 2
    elif mr >= t["weak"]:
        s = 1
    elif mr <= -t["weak"]:
        s = -1
    else:
        s = 0
    tag = "全天" if final else "盘中累计"
    reading = "%s主力 %s（%s 成交额）、散户 %s，合计 %s（%s）" % (tag, yi(main), pct(mr), yi(ret), yi(main + ret), pct(tr))
    if main < 0 and ret < 0:
        both = "主散双卖，筹码在撤"
    elif main > 0 and ret > 0:
        both = "主散双买，增量资金入场"
    elif main < 0 < ret:
        both = "主力出、散户接，筹码质量变差"
    else:
        both = "主力买、散户卖，筹码向强手集中"
    sig = {
        -2: both + " → 下一交易日缺买盘承接，下行压力大",
        -1: both + " → 下一交易日偏弱",
        0: "主力净流量小于成交额 0.5% → 资金对方向无明显指向",
        1: both + " → 下一交易日偏强",
        2: both + "、主力净买超过成交额 3% → 下一交易日大概率有资金推升",
    }[s]
    return s, reading, sig, mr


def f3_south(so, fl, south_market, amount):
    t = T["F3"]
    if not so or so.get("chg_value") is None:
        return 0, "南向持仓数据缺失", "无数据 → 不计分"
    sv = so["chg_value"]
    main = fl["MainNetFlow"] if fl else 0.0
    amt_note = "南向持仓日变动 %s（%s 股，%s 记录，T+2 结算口径＝约两个交易日前的成交）" % (
        yi(sv), "%+.2f 万" % (so["chg_shares"] / 1e4), so["date"])
    if sv > 0 and main >= 0:
        s = 2 if amount and sv >= t["same_dir_strong_pct"] / 100 * amount else 1
        sig = "南向加仓且主力同向净买 → 两路资金共振，下一交易日偏利好"
    elif sv > 0 and main < 0:
        cover = sv / abs(main)
        if cover >= t["cover_strong"]:
            s = 1
            sig = "南向加仓额是主力净流出的 %.1f 倍 → 南向承接盖过主力抛压，有托底；但口径滞后两日，只能减缓跌势、不足以单独翻转方向" % cover
        else:
            s = 0
            sig = "南向加仓仅覆盖主力净流出的 %.1f 倍 → 承接不足以抵消抛压，信号中性" % cover
    elif sv < 0 and main < 0:
        s = -2
        sig = "南向减仓且主力同向净流出 → 内外资同步撤离，下一交易日偏利空"
    elif sv < 0:
        s = -1
        sig = "南向减仓（主力未同步流出）→ 下一交易日偏弱"
    else:
        s, sig = 0, "南向持仓无变化 → 不计分"
    if south_market is not None:
        amt_note += "；全市场南向当日净%s %.2f 亿港元（收盘定值）" % ("买" if south_market >= 0 else "卖", abs(south_market))
        if south_market <= -t["market_big"]:
            s = clamp(s - 1)
            sig += "；全市场南向大额净卖，整体流动性偏紧 → 下调 1 分"
        elif south_market >= t["market_big"]:
            s = clamp(s + 1)
            sig += "；全市场南向大额净买 → 上调 1 分"
    else:
        amt_note += "；全市场南向定值（约 17:40 公布）未纳入"
    return s, "%s；对比今日主力净流 %s" % (amt_note, yi(main)), sig


def f4_tech(tech, final):
    t = T["F4"]
    if not tech:
        return 0, "技术指标接口无数据", "无数据 → 不计分", 0
    cur = tech[-1]
    prev = tech[-2] if len(tech) > 1 else None
    px, mid, low, up = cur["closePrice"], cur["BOLL_MID"], cur["BOLL_LOWER"], cur["BOLL_UPPER"]
    macd = cur["MACD"]
    pm = prev["MACD"] if prev else None
    rsi, j = cur.get("RSI_6"), cur.get("KDJ_J")
    widening = pm is not None and abs(macd) > abs(pm)
    if px < low and macd < 0 and widening:
        s = -2
    elif px < mid and macd < 0:
        s = -1
    elif px > mid and macd > 0 and pm is not None and macd > pm:
        s = 2
    elif px > mid:
        s = 1
    else:
        s = 0
    adj = ""
    if (rsi is not None and rsi < t["rsi_os"]) or (j is not None and j < t["j_os"]):
        s, adj = clamp(s + 1), "；超卖修正 +1（技术性反弹弹性）"
    elif (rsi is not None and rsi > t["rsi_ob"]) or (j is not None and j > t["j_ob"]):
        s, adj = clamp(s - 1), "；超买修正 −1（回踩风险）"
    dist_low = (px - low) / px * 100
    reading = "%s 收 %.2f；BOLL 下/中/上轨 %.2f／%.2f／%.2f（距下轨 %.1f%%）；MACD 柱 %.3f（前日 %s，%s）；RSI6 %.1f、KDJ J %.1f" % (
        cur["date"], px, low, mid, up, dist_low, macd, "%.3f" % pm if pm is not None else "—",
        "绝对值扩大" if widening else "收窄", rsi or 0, j or 0)
    sig = {
        -2: "跌破布林下轨且空头动能扩大 → 趋势加速下行，下一交易日偏弱",
        -1: "运行在布林中轨下方、MACD 仍为负 → 趋势偏空，反弹先看中轨压力",
        0: "指标互斥、趋势不明 → 技术面中性",
        1: "运行在布林中轨上方 → 趋势偏多",
        2: "站上中轨且 MACD 红柱放大 → 多头动能增强，下一交易日偏强",
    }[s] + adj
    return s, reading, sig, 1 if final else 0.5


def f5_short(sh):
    t = T["F5"]
    vals = [x for x in (sh or []) if x.get("ratio") is not None]
    if not vals:
        return 0, "官方卖空数据缺失", "无数据 → 不计分"
    last = vals[-1]
    prev = vals[-6:-1]
    if not prev:
        return 0, "官方卖空比 %.2f%%（%s，T−1），无 5 日均值" % (last["ratio"], last["date"]), "无可比基准 → 不计分"
    avg = sum(x["ratio"] for x in prev) / len(prev)
    d = last["ratio"] - avg
    if d <= -t["strong_pp"]:
        s = 2
    elif d <= -t["weak_pp"]:
        s = 1
    elif d >= t["strong_pp"] and last["ratio"] >= t["high_abs"]:
        s = -2
    elif d >= t["weak_pp"]:
        s = -1
    else:
        s = 0
    reading = "官方卖空比 %.2f%%（%s 全日，T−1；当日数据次日公布），前 %d 日均值 %.2f%%，变化 %+.2fpp；卖空额 %s" % (
        last["ratio"], last["date"], len(prev), avg, d, yi(last["amount"] or 0))
    sig = {
        2: "做空力量明显收缩 → 下行压力减轻",
        1: "卖空比回落 → 空头压力略减",
        0: "卖空比与均值持平 → 不计分",
        -1: "卖空比抬升 → 空头加码，下一交易日偏弱",
        -2: "卖空比大幅抬升且处高位 → 空头主导，下一交易日偏利空",
    }[s]
    return s, reading, sig


def f6_hk(us_idx, hk_date, now, kind, catalysts):
    t = T["F6"]
    if kind == "bank":
        s, c = 0, 0.5
        reading = "利率链（HIBOR／美债 2Y·10Y／加息概率）未接入自动数据源"
        sig = "无人工录入的利率事件 → 不计分"
    else:
        ud = us_idx["time"]
        uclose = dt.datetime.strptime(ud, "%Y-%m-%d").replace(tzinfo=HKT) + dt.timedelta(days=1, hours=5)
        hclose = dt.datetime.strptime(hk_date, "%Y-%m-%d").replace(tzinfo=HKT) + dt.timedelta(hours=16)
        chg = us_idx["change_percent"]
        if us_final(ud, now) and uclose > hclose:
            if chg >= t["strong_pct"]: s = 2
            elif chg >= t["weak_pct"]: s = 1
            elif chg <= -t["strong_pct"]: s = -2
            elif chg <= -t["weak_pct"]: s = -1
            else: s = 0
            c = 1
            reading = "纳指 %s 收盘 %s，在港股 %s 收市之后，尚未被港股定价" % (ud, pct(chg), hk_date)
            sig = "隔夜外盘%s、港股尚未反映 → 下一交易日开盘%s" % ("走强" if chg > 0 else "走弱", "偏高开" if chg > 0 else "偏低开") if s else "隔夜外盘波动小 → 不计分"
        else:
            s, c = 0, 0.5
            reading = "纳指 %s 收盘 %s 已被港股 %s 交易时段定价；美东下一交易日（约 22:30 HKT 开盘）结果未知" % (ud, pct(chg), hk_date)
            sig = "外盘信息已兑现、下一场未发生 → 不计分"
    for cs, ctext in catalysts:
        s = clamp(s + cs)
        sig += "；人工催化 %+d：%s" % (cs, ctext)
        c = max(c, 0.5)
    return s, reading, sig, c


def f_us_volume(q):
    t = T["F2us"]
    vr, chg = q.get("volume_ratio") or 0, q["change_percent"]
    if vr >= t["vr_strong"] and chg > t["flat_chg"]: s = 2
    elif vr >= t["vr_strong"] and chg < -t["flat_chg"]: s = -2
    elif abs(chg) < t["flat_chg"]: s = 0
    elif chg > 0: s = 1
    else: s = -1
    reading = "量比 %.2f、涨跌 %s、成交额 %.0f 亿美元" % (vr, pct(chg), (q.get("amount") or 0) / 1e8)
    sig = {2: "放量上涨 → 增量资金确认，次日偏强", 1: "平量上涨 → 偏强但缺量能确认", 0: "涨跌幅小 → 量能无指向",
           -1: "平量下跌 → 偏弱", -2: "放量下跌 → 抛压确认，次日偏弱"}[s]
    return s, reading, sig


def f_us_post(q):
    t = T["F3us"]
    p = q.get("post_market_price_chg_pct")
    if not isinstance(p, (int, float)):
        return 0, "无盘后／期货数据", "无数据 → 不计分", 0
    if p >= t["strong"]: s = 2
    elif p >= t["weak"]: s = 1
    elif p <= -t["strong"]: s = -2
    elif p <= -t["weak"]: s = -1
    else: s = 0
    reading = "盘后价 %.2f（%s）" % (q.get("post_market_price") or 0, pct(p))
    sig = {2: "盘后大幅走高 → 次日开盘偏高", 1: "盘后小幅走高 → 次日开盘偏强", 0: "盘后波动小 → 不计分",
           -1: "盘后走低 → 次日开盘偏弱", -2: "盘后大幅走低 → 次日开盘偏低"}[s]
    return s, reading, sig, 1


def f_us_rating(r):
    t = T["F5us"]
    if not r:
        return 0, "评级数据缺失", "无数据 → 不计分"
    inc, dec = r.get("ratingIncCnt") or 0, r.get("ratingDecCnt") or 0
    net = inc - dec
    if net >= t["strong"]: s = 2
    elif net >= t["weak"]: s = 1
    elif net <= -t["strong"]: s = -2
    elif net <= -t["weak"]: s = -1
    else: s = 0
    reading = "评级 %d 家：买入 %d／持有 %d／卖出 %d；上调 %d、下调 %d（近期口径）" % (
        r.get("ratingCnt") or 0, r.get("ratingBuyCnt") or 0, r.get("ratingHoldCnt") or 0, r.get("ratingSellCnt") or 0, inc, dec)
    sig = {2: "卖方集中上调 → 预期改善，偏多", 1: "上调多于下调 → 偏多", 0: "调整均衡 → 不计分",
           -1: "下调多于上调 → 偏空", -2: "卖方集中下调 → 预期恶化，偏空"}[s]
    return s, reading, sig


# ---------------- 合成 ----------------
def combine(factors, w, caps_ctx):
    """A 路线：结论仍由两道闸给出（影子模式，方向零漂移）；置信度改为
    校准概率锐度 x 校准质量 x 数据可得性（冷启动时退化为证据强度），
    修 D1 震荡反向定义 / D2 伪独立加权 / D3 硬截断跳变。"""
    cc, k = CFG["conclusion"], CFG["confidence"]
    S = sum(w[k2] * f["score"] for k2, f in factors.items()) / 2
    nz = sum(w[k2] for k2, f in factors.items() if f["score"] != 0)
    same = sum(w[k2] for k2, f in factors.items() if f["score"] * S > 0)
    A = same / nz if nz else 0.0
    C = sum(w[k2] * f["c"] for k2, f in factors.items())
    if S >= cc["dir_gate"] and A >= cc["agree_gate"]:
        concl = "看涨"
    elif S <= -cc["dir_gate"] and A >= cc["agree_gate"]:
        concl = "看跌"
    else:
        concl = "震荡"

    # D1：震荡时方向强度取「S 靠近 0」，但必须乘以有效信息量（非零因子权重和）。
    # 六因子全零 / 近乎全零＝模型没有信息，不能因为 S=0 就判成「高度确信震荡」。
    active = nz
    D = min(abs(S) / cc["full_strength_S"], 1) if concl != "震荡" else max(0.0, 1 - abs(S) / cc["dir_gate"]) * active
    Ap = max(0.0, (A - 0.5) / 0.5)

    cp = calib_probs(S)
    enabled = cp is not None
    if enabled:
        pmax = max(cp.values())
        sharp = max(0.0, (pmax - 1.0 / 3) / (2.0 / 3))
        base = k["sharp_w"] * sharp + k["sharp_C_w"] * C
        quality = max(0.0, 1.0 - (CALIB.get("ece") or 0.0))
        lab = {"p_up": "看涨", "p_flat": "震荡", "p_down": "看跌"}[max(cp, key=cp.get)]
        agreement = 1 if lab == concl else 0
        semantics = "校准概率锐度 × 校准质量 × 数据可得性"
    else:
        base = k["wD"] * D + k["wC"] * C  # D2：A' 已移出主项
        quality, sharp, agreement = 1.0, None, ""
        semantics = "证据强度（未校准，非命中概率）"
        cp = {"p_up": None, "p_flat": None, "p_down": None}

    # D3：乘性折扣取代硬截断，连续、可分解
    dcfg, disc, why = k["discounts"], 1.0, []
    if C < dcfg["incomplete_C"][0]:
        disc *= dcfg["incomplete_C"][1]
        why.append("数据完整度 C=%.2f<%.1f → ×%.2f" % (C, dcfg["incomplete_C"][0], dcfg["incomplete_C"][1]))
    big = (caps_ctx["range"] >= k["big_range_pct"] or abs(caps_ctx["chg"]) >= k["big_chg_pct"]
           or (caps_ctx["chg10"] is not None and abs(caps_ctx["chg10"]) >= k["big_10d_pct"]))
    if big:
        disc *= dcfg["big_move"]
        why.append("大幅波动（振幅/涨跌/10日）→ ×%.2f" % dcfg["big_move"])
    if caps_ctx["event"]:
        disc *= dcfg["event"]
        why.append("下一交易日前有重大事件（%s）→ ×%.2f" % (caps_ctx["event"], dcfg["event"]))
    if concl == "震荡":
        disc *= dcfg["range_conclusion"]
        why.append("震荡结论（多空互抵不排除单边突破）→ ×%.2f" % dcfg["range_conclusion"])

    raw = 100 * base * quality
    conf = int(round(raw * disc))
    band = next(b for th, b in k["bands"] if conf >= th)
    if band == "信号不足":
        concl = "震荡"
    return {"S": S, "A": A, "C": C, "D": D, "Ap": Ap, "active": active,
            "raw": raw, "cap": 100, "cap_why": why,
            "evidence": base, "discount": disc, "disc_why": "；".join(why) or "无",
            "calib_enabled": enabled, "calib_method": CALIB.get("method", ""),
            "p_up": cp["p_up"], "p_flat": cp["p_flat"], "p_down": cp["p_down"],
            "p_max": max([v for v in cp.values() if v is not None], default=None),
            "sharpness": sharp, "ece": CALIB.get("ece"), "brier": CALIB.get("brier"),
            "n_samples": CALIB.get("n_samples", 0), "calib_agreement": agreement,
            "confidence_semantics": semantics, "model_version": "v2",
            "conclusion": concl, "confidence": conf, "band": band}


def reason(factors, names, w, res, levels, target):
    concl, S = res["conclusion"], res["S"]
    contrib = {k: w[k] * f["score"] for k, f in factors.items()}
    pos_w = sum(w[k] for k, f in factors.items() if f["score"] > 0)
    neg_w = sum(w[k] for k, f in factors.items() if f["score"] < 0)
    zero_w = 1 - pos_w - neg_w
    sign = -1 if S < 0 else 1
    drivers = sorted([k for k in factors if contrib[k] * sign > 0], key=lambda k: -abs(contrib[k]))[:2]
    counters = sorted([k for k in factors if contrib[k] * sign < 0], key=lambda k: -abs(contrib[k]))[:2]
    circ = "①②③④"
    parts = []
    if drivers:
        parts.append("主驱动：" + "；".join("%s %s（%+d）：%s" % (circ[i], names[k], factors[k]["score"], factors[k]["signal"]) for i, k in enumerate(drivers)))
    if counters:
        cw = sum(w[k] for k in counters)
        txt = "对冲因素：" + "；".join("%s（%+d）：%s" % (names[k], factors[k]["score"], factors[k]["signal"]) for k in counters)
        if concl != "震荡":
            txt += "——反向因子权重合计 %d%%，不足以翻转方向" % round(cw * 100)
        parts.append(txt)
    sup, res_ = levels["support"], levels["resist"]
    sup_t = "／".join("%.2f" % x[0] for x in sup) or "—"
    res_t = "／".join("%.2f" % x[0] for x in res_) or "—"
    if concl == "看跌":
        tail = "%s %s偏弱，收复 %s 前反弹视为修复；下方先看 %s" % (target, "大概率" if res["band"] == "高" else "倾向", res_t.split("／")[0], sup_t)
    elif concl == "看涨":
        tail = "%s %s偏强，站稳 %s 上方延续；跌破则转弱" % (target, "大概率" if res["band"] == "高" else "倾向", sup_t.split("／")[0])
    else:
        tail = "多空因子相互抵消，%s 大概率在 %s—%s 区间震荡" % (target, sup_t.split("／")[0], res_t.split("／")[0])
    parts.append("净判断：看跌因子权重 %d%%、看涨因子 %d%%、中性 %d%%（合成分 S=%+.2f）→ %s。" % (
        round(neg_w * 100), round(pos_w * 100), round(zero_w * 100), S, tail))
    return "。".join(parts)


def key_levels(q, tech):
    px = q["price"]
    cand_s, cand_r = [], []
    cur = tech[-1] if tech else {}
    for v, n in ((q["low"], "日内低"), (cur.get("BOLL_LOWER"), "BOLL 下轨"), (cur.get("MA_5"), "MA5"), (cur.get("BOLL_MID"), "BOLL 中轨"),
                 (q["prev_close"], "前收"), (cur.get("MA_20"), "MA20")):
        if not isinstance(v, (int, float)):
            continue
        (cand_s if v < px else cand_r).append((v, n))
    cand_s = sorted(set(cand_s), key=lambda x: -x[0])[:2]
    cand_r = sorted(set(cand_r), key=lambda x: x[0])[:2]
    return {"support": cand_s, "resist": cand_r}


def mid_view(q, tech, so):
    cur = tech[-1] if tech else {}
    sc, why = 0, []
    ma60 = cur.get("MA_60")
    if isinstance(ma60, (int, float)):
        sc += 1 if q["price"] > ma60 else -1
        why.append("收盘%s MA60 %.2f" % ("高于" if q["price"] > ma60 else "低于", ma60))
    c20 = q.get("chg_20d")
    if isinstance(c20, (int, float)):
        sc += 1 if c20 > 0 else -1
        why.append("20 日 %s" % pct(c20))
    c60 = q.get("chg_60d")
    if isinstance(c60, (int, float)):
        why.append("60 日 %s" % pct(c60))
    if so and so.get("q_chg_shares") is not None:
        sc += 1 if so["q_chg_shares"] > 0 else -1
        why.append("南向季度%s %.0f 万股（中期筹码%s）" % ("增持" if so["q_chg_shares"] > 0 else "减持", abs(so["q_chg_shares"]) / 1e4,
                                                 "流入" if so["q_chg_shares"] > 0 else "流出"))
    label = {3: "看多", 2: "看多", 1: "中性偏多", 0: "中性", -1: "中性偏空", -2: "看空", -3: "看空"}[max(-3, min(3, sc))]
    return label, "；".join(why)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--snap", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--south-market", type=float, default=None, help="全市场南向当日净买定值（亿港元，净卖为负）")
    ap.add_argument("--catalyst", action="append", default=[], help="CODE:+1:理由")
    ap.add_argument("--event", action="append", default=[], help="CODE:事件")
    ap.add_argument("--halt", action="append", default=[], help="下一交易日休市的 CODE")
    ap.add_argument("--now", default=None, help="测试用，YYYY-MM-DD HH:MM（HKT）")
    a = ap.parse_args()
    snap = json.load(open(a.snap, encoding="utf-8"))
    now = dt.datetime.strptime(a.now, "%Y-%m-%d %H:%M").replace(tzinfo=HKT) if a.now else dt.datetime.fromisoformat(snap["fetched_iso"])
    cats, evs = {}, {}
    for x in a.catalyst:
        c, s, t = x.split(":", 2); cats.setdefault(c, []).append((int(s), t))
    for x in a.event:
        c, t = x.split(":", 1); evs[c] = t
    Q = snap["quote"]
    names_idx = {"hkHSTECH": "恒科", "hkHSI": "恒指", "usIXIC": "纳指", "usINX": "标普500"}
    cards = []
    for it in CFG["universe"]["hk"] + CFG["universe"]["us"]:
        code, kind = it["code"], it["kind"]
        q = Q.get(code)
        if not q:
            cards.append({"code": code, "name": it["name"], "error": "行情缺失"}); continue
        b = Q.get(it["bench"])
        w, names = CFG["weights"][kind], CFG["factor_names"][kind]
        is_hk = kind in ("hk", "bank")
        final = hk_final(q["time"], now) if is_hk else us_final(q["time"], now)
        fc = 1 if final else 0.5
        tech = snap["tech"].get(code) or []
        F = {}
        s, r, sg, ex = f1_price(q, b, names_idx.get(it["bench"], it["bench"]), final)
        F["F1"] = {"score": s, "c": fc, "reading": r, "signal": sg}
        if is_hk:
            fl = snap["flow"].get(code)
            s, r, sg, _ = f2_flow(fl, q.get("amount"), final)
            F["F2"] = {"score": s, "c": fc if fl else 0, "reading": r, "signal": sg}
            s, r, sg = f3_south(snap["south"].get(code), fl, a.south_market, q.get("amount"))
            F["F3"] = {"score": s, "c": 0.5 if snap["south"].get(code) else 0, "reading": r, "signal": sg}
            s, r, sg, c4 = f4_tech(tech, final)
            F["F4"] = {"score": s, "c": c4 if tech else 0, "reading": r, "signal": sg}
            s, r, sg = f5_short(snap["short"].get(code))
            F["F5"] = {"score": s, "c": 0.5, "reading": r, "signal": sg}
            s, r, sg, c6 = f6_hk(Q["usIXIC"], q["time"], now, kind, cats.get(code, []))
            F["F6"] = {"score": s, "c": c6, "reading": r, "signal": sg}
            target = next_weekday(q["time"])  # 盘中快照同样预测下一交易日（docs/10 §1）；休市顺延由交易日历校正
            base = "港股 %s 收盘（%s）" % (q["time"], "final" if final else "盘中快照")
        else:
            s, r, sg = f_us_volume(q)
            F["F2"] = {"score": s, "c": fc, "reading": r, "signal": sg}
            s, r, sg, c3 = f_us_post(q)
            F["F3"] = {"score": s, "c": c3, "reading": r, "signal": sg}
            s, r, sg, c4 = f4_tech(tech, final)
            F["F4"] = {"score": s, "c": c4 if tech else 0, "reading": r, "signal": sg}
            if kind == "usidx":
                F["F5"] = {"score": 0, "c": 0, "reading": "指数不适用", "signal": "权重并入宏观与催化"}
            else:
                s, r, sg = f_us_rating(snap["rating"].get(code))
                F["F5"] = {"score": s, "c": 0.5, "reading": r, "signal": sg}
            s6, sg6 = 0, "无人工输入的宏观事件 → 不计分"
            for cs, ct in cats.get(code, []):
                s6 = clamp(s6 + cs); sg6 = "人工催化 %+d：%s" % (cs, ct)
            F["F6"] = {"score": s6, "c": 0.5, "reading": "利率预期／财报／听证会等事件（人工录入）", "signal": sg6}
            target = next_weekday(q["time"])  # 盘中快照同样预测下一交易日（docs/10 §1）；休市顺延由交易日历校正
            base = "美股 %s 收盘（%s）" % (q["time"], "final" if final else "未收盘")
        ctx = {"range": q.get("range_pct") or 0, "chg": q["change_percent"], "chg10": q.get("chg_10d"), "event": evs.get(code)}
        res = combine(F, w, ctx)
        lv = key_levels(q, tech)
        if code in a.halt:
            res.update(conclusion="休市", confidence=0, band="—")
        mv = mid_view(q, tech, snap["south"].get(code) if is_hk else None)
        cards.append({
            "code": code, "name": it["name"], "tag": it["tag"], "kind": kind, "weights": w, "names": names,
            "factors": F, "result": res, "levels": lv, "mid": mv, "final": final,
            "price": q["price"], "chg": q["change_percent"], "quote_date": q["time"],
            "base": base, "target": target,
            "reason": reason(F, names, w, res, lv, target) if res["conclusion"] != "休市" else "下一交易日休市，不出结论",
        })
    out = {"fetched_at": snap["fetched_at"], "now": now.strftime("%Y-%m-%d %H:%M HKT"), "south_market": a.south_market,
           "gaps": snap.get("gaps", []), "cards": cards, "context": {k: Q.get(k) for k in CFG["universe"]["context"]},
           "quote_meta": {c: {"amount": (Q.get(c) or {}).get("amount"),
                              "volume_ratio": (Q.get(c) or {}).get("volume_ratio")} for c in Q},
           "short_dates": {c: next((x["date"] for x in reversed(v) if x.get("ratio") is not None), None) for c, v in snap["short"].items()},
           "south_date": next((v["date"] for v in snap["south"].values() if v.get("date")), None),
           "flow_date": next((v.get("EndDate") for v in snap["flow"].values()), None),
           "tech_dates": {c: (v[-1]["date"] if v else None) for c, v in snap["tech"].items()}}
    json.dump(out, open(a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    for c in cards:
        if "error" in c:
            print("%-10s ERROR %s" % (c["code"], c["error"])); continue
        r = c["result"]
        print("%-11s %-8s %s  置信度 %3d（%s） S=%+.2f A=%.2f C=%.2f raw=%.0f cap=%d | %s" % (
            c["code"], c["name"], r["conclusion"], r["confidence"], r["band"], r["S"], r["A"], r["C"], r["raw"], r["cap"],
            " ".join("%s%+d" % (k, f["score"]) for k, f in c["factors"].items())))


if __name__ == "__main__":
    main()
