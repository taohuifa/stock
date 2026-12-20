# -*- coding: utf-8 -*-
"""取数层：调用 westock CLI，解析 markdown 表格，产出带取数时间的快照 snapshot.json。

用法：python fetch.py --out DIR
"""
import argparse, datetime as dt, json, os, re, shutil, subprocess, sys
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
HKT = dt.timezone(dt.timedelta(hours=8))


def westock_bin():
    for p in (shutil.which("westock"), os.path.expanduser("~/.local/bin/westock.exe"),
              os.path.expanduser("~/.local/bin/westock")):
        if p and os.path.exists(p):
            return p
    sys.exit("westock CLI 未安装：node <finance-data>/skills/westock-data/scripts/setup.cjs")


def run(args):
    r = subprocess.run([westock_bin()] + args, capture_output=True, timeout=90)
    return r.stdout.decode("utf-8", "replace")


def tables(text):
    """解析输出中的全部 markdown 表格 -> [[{col: val}]]"""
    out, cur, head = [], None, None
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("|") and s.endswith("|"):
            cells = [c.strip() for c in s.strip("|").split("|")]
            if head is None:
                head, cur = cells, []
            elif set("".join(cells)) <= set("-: "):
                continue
            else:
                cur.append(dict(zip(head, cells)))
        else:
            if head is not None:
                out.append(cur)
            head, cur = None, None
    if head is not None:
        out.append(cur)
    return out


def num(v):
    if v is None:
        return None
    v = str(v).strip().replace(",", "")
    if v in ("", "-", "--", "None", "null"):
        return None
    try:
        return float(v)
    except ValueError:
        return None


def rows(text):
    t = tables(text)
    return [r for tb in t for r in tb]


def by_code(rs, key="code"):
    return {r.get(key): r for r in rs if r.get(key)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    cfg = json.load(open(os.path.join(HERE, "config.json"), encoding="utf-8"))
    hk = [x["code"] for x in cfg["universe"]["hk"]]
    us = [x["code"] for x in cfg["universe"]["us"]]
    ctx = cfg["universe"]["context"]
    allq = list(dict.fromkeys(hk + us + ctx))
    now = dt.datetime.now(HKT)
    start = (now - dt.timedelta(days=14)).strftime("%Y-%m-%d")
    end = now.strftime("%Y-%m-%d")

    jobs = {
        "quote": ["quote", ",".join(allq)],
        "flow": ["fund", "flow", ",".join(hk)],
        "south": ["fund", "south-holding", ",".join(hk)],
    }
    for c in hk + us:
        jobs["tech:" + c] = ["technical", c.split(".")[0], "--limit", "3"]  # 美股技术指标须去掉 .OQ/.N 后缀
    for c in hk:
        jobs["short:" + c] = ["fund", "short", c, "--start", start, "--end", end]
    for c in us:
        if not c.startswith("usIXIC"):
            jobs["rating:" + c] = ["rating", c]

    with ThreadPoolExecutor(max_workers=8) as ex:
        res = dict(zip(jobs, ex.map(run, jobs.values())))

    snap = {"fetched_at": now.strftime("%Y-%m-%d %H:%M:%S HKT"), "fetched_iso": now.isoformat(),
            "quote": {}, "flow": {}, "south": {}, "tech": {}, "short": {}, "rating": {}, "gaps": []}
    for c, r in by_code(rows(res["quote"])).items():
        snap["quote"][c] = {k: (num(v) if num(v) is not None else v) for k, v in r.items()}
    for c, r in by_code(rows(res["flow"])).items():
        snap["flow"][c] = {k: (num(v) if num(v) is not None else v) for k, v in r.items()}
    south_date = re.search(r"南下持仓（(\d{4}-\d{2}-\d{2})）", res["south"])
    for c, r in by_code(rows(res["south"])).items():
        snap["south"][c] = {"date": south_date.group(1) if south_date else None,
                            "ratio": num(r.get("持有比例(%)")), "shares": num(r.get("持股数量")),
                            "chg_value": num(r.get("日变动市值")), "chg_shares": num(r.get("日变动份额")),
                            "q_chg_value": num(r.get("季变动市值")), "q_chg_shares": num(r.get("季变动份额"))}
    for k, txt in res.items():
        if k.startswith("tech:"):
            c = k[5:]
            rs = sorted([r for r in rows(txt) if r.get("date")], key=lambda r: r["date"])
            snap["tech"][c] = [{kk: (num(v) if num(v) is not None else v) for kk, v in r.items()} for r in rs[-2:]]
            if not rs:
                snap["gaps"].append("%s 技术指标接口返回空" % c)
        elif k.startswith("short:"):
            c = k[6:]
            rs = sorted([r for r in rows(txt) if r.get("date")], key=lambda r: r["date"])
            snap["short"][c] = [{"date": r["date"], "ratio": num(r.get("ShortRatio")),
                                 "amount": num(r.get("ShortAmount")), "close": num(r.get("ClosePrice"))} for r in rs]
        elif k.startswith("rating:"):
            c = k[7:]
            rs = rows(txt)
            snap["rating"][c] = {kk: num(v) for kk, v in rs[0].items()} if rs else {}
    for c in allq:
        if c not in snap["quote"]:
            snap["gaps"].append("%s 行情缺失" % c)
    p = os.path.join(a.out, "snapshot.json")
    json.dump(snap, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("snapshot ->", p, "| quote %d flow %d south %d tech %d short %d | gaps %d" % (
        len(snap["quote"]), len(snap["flow"]), len(snap["south"]), len(snap["tech"]), len(snap["short"]), len(snap["gaps"])))


if __name__ == "__main__":
    main()
