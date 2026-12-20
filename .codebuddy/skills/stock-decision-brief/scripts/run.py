# -*- coding: utf-8 -*-
"""一键编排：取数 -> 打分 -> 渲染 -> 校验。每次执行都重新取数（G1）。
用法：
  python run.py --out J:/temp/stock/.workbuddy/tmp/newsNNN
       [--south-market -96.27] [--catalyst hk00005:+1:HIBOR回落] [--event usNVDA.OQ:财报] [--halt usIXIC]
  python run.py --out DIR --rescore   # 不重新取数，只用已有快照重算（仅限调阈值自测，正式交付禁用）
"""
import argparse, os, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))


def sh(args):
    r = subprocess.run([sys.executable] + args, cwd=HERE)
    if r.returncode:
        sys.exit("步骤失败：%s" % " ".join(args[:1]))


ap = argparse.ArgumentParser()
ap.add_argument("--out", required=True)
ap.add_argument("--south-market", default=None)
ap.add_argument("--catalyst", action="append", default=[])
ap.add_argument("--event", action="append", default=[])
ap.add_argument("--halt", action="append", default=[])
ap.add_argument("--rescore", action="store_true")
ap.add_argument("--title", default=None)
ap.add_argument("--log", default=None, help="派生表 scoring_log.csv 路径，默认由 --out 推导")
ap.add_argument("--panel", default=None, help="原输入面板根目录，默认 <workspace>/training")
a = ap.parse_args()
os.makedirs(a.out, exist_ok=True)
snap, scored = os.path.join(a.out, "snapshot.json"), os.path.join(a.out, "scored.json")


def logpath(out, override=None):
    if override:
        return os.path.abspath(override)
    p = os.path.abspath(out)
    for _ in range(3):
        p = os.path.dirname(p)
    return os.path.join(p, "training", "scoring_log.csv")


log = logpath(a.out, a.log)
rp = ["--out", a.out] + (["--panel", a.panel] if a.panel else []) + (["--score-log", a.log] if a.log else [])
extra = []
if a.south_market is not None:
    extra += ["--south-market", str(a.south_market)]
for k in ("catalyst", "event", "halt"):
    for v in getattr(a, k):
        extra += ["--" + k, v]
if not a.rescore:
    sh(["fetch.py", "--out", a.out])
    # 原输入是唯一事实源：先无损保存完整快照 + 人工输入
    sh(["rawpanel.py", "--capture"] + rp + extra)
# 闭环：回填往期实况（原输入表 + 派生表同步）→ 重拟合校准器 → 打分 → 本期落库
if os.path.exists(log):
    sh(["rawpanel.py", "--backfill"] + rp)
sh(["calibration.py", "--log", log])
sh(["score.py", "--snap", snap, "--out", scored] + extra)
sh(["scorelog.py", "--append", "--scored", scored, "--log", log])
sh(["render.py", "--scored", scored, "--out", a.out] + (["--title", a.title] if a.title else []))
r = subprocess.run([sys.executable, "check.py", os.path.join(a.out, "cards.html")], cwd=HERE)
print("产物：", os.path.join(a.out, "cards.html"), "｜嵌入片段：", os.path.join(a.out, "cards_fragment.html"))
print("训练面板：", log)
sys.exit(r.returncode)
