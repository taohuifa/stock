# -*- coding: utf-8 -*-
"""校验层：检查结论卡 / 晨报 HTML 是否满足 docs/10 与 skill 闸门。
用法：python check.py FILE.html [--cards 8]   退出码 0=全过，1=有 FAIL
"""
import argparse, re, sys

ap = argparse.ArgumentParser()
ap.add_argument("file")
ap.add_argument("--cards", type=int, default=8)
a = ap.parse_args()
s = open(a.file, encoding="utf-8").read()
P, F = [], []


def ck(name, ok, extra=""):
    (P if ok else F).append(name)
    if not ok:
        print("FAIL %-34s %s" % (name, extra))


# G2 数据基准置顶
i_basis = s.find("数据基准")
i_card = s.find('class="card"')
ck("G2.basis_present", i_basis > 0)
ck("G2.basis_before_cards", 0 < i_basis < i_card)
for kw in ("取数时间", "官方卖空", "T−1", "T+2", "结论对应的目标日"):
    ck("G2.basis_has_" + kw, kw in s[i_basis:i_card] if i_basis > 0 else False)

# G3 每张卡：结论 + 置信度 + 6 因子 + 理由 + 关键价位 + 中期观点
cards = re.findall(r'<div class="card" data-code="([^"]+)" data-conclusion="([^"]+)" data-confidence="(\d+)">(.*?)</div><div class="card"|'
                   r'<div class="card" data-code="([^"]+)" data-conclusion="([^"]+)" data-confidence="(\d+)">', s, re.S)
blocks = re.split(r'(?=<div class="card" data-code=)', s)[1:]
ck("G3.card_count", len(blocks) == a.cards, "%d != %d" % (len(blocks), a.cards))
for b in blocks:
    code = re.search(r'data-code="([^"]+)"', b).group(1)
    concl = re.search(r'data-conclusion="([^"]+)"', b).group(1)
    conf = int(re.search(r'data-confidence="(\d+)"', b).group(1))
    ck("G3.%s.conclusion" % code, concl in ("看涨", "看跌", "震荡", "休市"), concl)
    ck("G3.%s.confidence" % code, 0 <= conf <= 100)
    ck("G3.%s.six_factors" % code, all(("<td>F%d " % i) in b for i in range(1, 7)))
    ck("G3.%s.reason" % code, "判断理由：" in b and "净判断" in b)
    ck("G3.%s.levels" % code, "关键价位：" in b)
    ck("G3.%s.mid" % code, "中期观点" in b)

# 阶段 1（2026-12-04，docs/10 §1.1）：判定边界（非预测）。
# 旧报告尚未渲染该字段时整组跳过，保证对历史交付物回归不改判据。
if "判定边界" in s:
    n_bnd = s.count("判定边界（非预测）")
    ck("BND.per_card", n_bnd == len(blocks), "%d != %d" % (n_bnd, len(blocks)))
    ck("BND.disclaimer", "不是目标价" in s and "不是预期股价" in s)
    ck("BND.no_direction_takeover", "不参与打分与置信度" in s)
    ck("BND.band_disclosed", "±0.5%" in s and "±1.0%" in s)

# 阶段 2-lite（2026-12-08，docs/10 §1.2）：结论对应价位（目标价）与一览表。
# 旧报告无该字段时整组跳过，保证历史交付物回归判据不变。
if "结论对应价位（目标价）" in s:
    ck("TGT.per_card", s.count('<b>结论对应价位（目标价）：</b>') == len(blocks),
       "%d != %d" % (s.count('<b>结论对应价位（目标价）：</b>'), len(blocks)))
    ck("TGT.table", "结论 → 目标价一览" in s and "目标价（次日收盘）" in s)
    ck("TGT.discipline", "不是由置信度折算的点估计" in s and "不参与打分与置信度" in s)
    ck("TGT.target_day", "收盘目标" in s)

# 废止项零残留
for bad in ("什么情况下算错", "不构成看涨", "不构成结论", "方向分布", "三档"):
    ck("BAN." + bad, bad not in s)

# A 路线：校准状态必须披露、旧置信度公式零残留、折扣口径可见
ck("CALIB.status_disclosed", ("校准状态" in s) or ("校准概率" in s))
ck("CALIB.no_old_formula", "0.5×方向强度 + 0.3×因子一致度" not in s)
ck("CALIB.discount_disclosed", "风险折扣" in s)

# 全内联 / 结构
ck("INLINE.no_ext", not re.search(r"<script\b|<iframe\b|<link\b|<img\b|@import\s", s, re.I))
# 幂等守卫：同一套卡片样式不得被重复注入（读-改-写自引用缺陷）
_style = re.search(r"<style>(.*?)</style>", s, re.S)
if _style:
    _card_marker = ".sdb .card{"
    ck("STRUCT.no_dup_card_css", _style.group(1).count(_card_marker) <= 1,
       "count=%d" % _style.group(1).count(_card_marker))
ck("STRUCT.div_balance", s.count("<div") == s.count("</div>"), "%d/%d" % (s.count("<div"), s.count("</div>")))
ck("ESC.no_bare_amp", not re.search(r"&(?!amp;|lt;|gt;|quot;|#\d+;|#x[0-9a-fA-F]+;|nbsp;)", s))
ck("ESC.no_double", "&amp;amp;" not in s)
ck("LEAK.no_interface", not re.search(r"\bdata_[a-z_]+|westock|\.py\b|snapshot\.json", s))

print("PASS %d / FAIL %d" % (len(P), len(F)))
sys.exit(1 if F else 0)
