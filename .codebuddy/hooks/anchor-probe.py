#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""锚点检查点 hook（移植自「维度锚点」方案；真源层已换成本项目口径）。

三模式：
  pre  —— 计数 +1，命中间隔时读磁盘真源生成文本，按 call_id 写缓存
  post —— 取缓存，输出 additionalContext（本 IDE 仅 PostToolUse 的它能进模型），删缓存
  show —— 手动打印同一份文本，不计数、不改状态

不变式：窗口是工作记忆，磁盘才是存储；hook 在循环固定点执行 → 保证检查点必然出现，
additionalContext 只是上下文 → 不保证模型遵守；事实由脚本算，不让模型自评「我记不记得」。
Python 标准库、无第三方依赖；避开 3.7+ 特性（兼容 3.6.8）。
"""
import hashlib
import io
import json
import os
import re
import sys
import tempfile
import time

# ---------------------------------------------------------------- 常量
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))  # .codebuddy/hooks/ -> 工作区根

DEFAULT_INTERVAL = 6
MIN_INTERVAL = 5
MAX_INTERVAL = 8
BUDGET_STEPS = 40          # 工具调用次数代理，非 token
CACHE_TTL = 600
STATE_PATH = os.path.join(ROOT, ".codebuddy", "anchor-probe.local.json")
CACHE_DIR = os.path.join(tempfile.gettempdir(), "stock-anchor-probes")  # 项目专属，防多项目串台

# 真源（项目特定）：training/todo.md 是「当前目标 / 编号任务 / 待办」的唯一事实源
TODO_FILE = os.path.join(ROOT, "training", "todo.md")

# ③ 的口径来自 docs/spec/05-user-focus.md §3 自检红线、skill G1 最新数据、
#    AGENTS.md §3 顺序纪律；写死在模板里作为提示级提醒，不冒充磁盘事实。
DEVIATION_HINT = (
    "若当前动作与上述目标 / 待办不符，或出现「沿用上一轮读数下结论」「先写报告后复查」"
    "「结论与交付物两版并存」「把实现 / 验证降级成整理」「改阈值凑数」，即判定偏离："
    "贴回上述真源并重新给出下一步计划，不要自行延续当前方向。"
)
BUDGET_NOTE = "token 用量在 hook payload 中不可得，预算以工具调用次数 + 会话分钟代理。"


# ---------------------------------------------------------------- 真源层（项目特定，移植时替换这三个函数）
def read_text(path):
    try:
        with io.open(path, "r", encoding="utf-8", errors="replace") as fh:
            return fh.read()
    except (IOError, OSError):
        return None


def todo_lines():
    text = read_text(TODO_FILE)
    if text is None:
        return []
    return [ln.rstrip() for ln in text.splitlines()]


def missing(label):
    return "无可用真源（{} 不可读，不猜测）".format(label)


def current_requirement():
    """① 当前目标：当前目标标题（阶段 / 状态口径）+ 主线行。"""
    lines = todo_lines()
    if not lines:
        return missing("training/todo.md")
    stamp = ""
    main = ""
    for ln in lines:
        if not stamp and ln.startswith("## 当前目标"):
            stamp = ln.lstrip("# ").strip()
        if ln.lstrip("- ").startswith("主线："):
            main = ln.lstrip("- ").strip()
            break
    if not main:
        return "无可用真源（training/todo.md 缺「主线」行，不猜测）"
    return "{}｜{}".format(stamp, main) if stamp else main


def next_step():
    """② 下一步计划：todo.md 里显式登记的「待办：」行，不用 ls -t 猜最近文件。"""
    lines = todo_lines()
    if not lines:
        return missing("training/todo.md")
    for ln in reversed(lines):
        if "待办：" in ln:
            return ln.lstrip("- ").strip()
    return "无可用真源（training/todo.md 缺「待办」行，不猜测）"


def progress():
    """① 进度：编号清单中标注「已完成 / 已结项」的项数 / 总项数。"""
    lines = todo_lines()
    if not lines:
        return None
    total = 0
    done = 0
    for ln in lines:
        m = re.match(r"^\s*(\d+)\.\s+(.+)$", ln)
        if not m:
            continue
        total += 1
        if "已完成" in m.group(2) or "已结项" in m.group(2):
            done += 1
    if total == 0:
        return None
    return (done, total, int(round(100.0 * done / total)))


# ---------------------------------------------------------------- 状态与缓存（骨架，移植时不用改）
def load_state():
    try:
        with io.open(STATE_PATH, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        if isinstance(data, dict):
            return {"steps": int(data.get("steps", 0)),
                    "started_at": float(data.get("started_at", time.time()))}
    except (IOError, OSError, ValueError, TypeError):
        pass
    return {"steps": 0, "started_at": time.time()}


def save_state(state):
    tmp = STATE_PATH + ".tmp"
    with io.open(tmp, "w", encoding="utf-8") as fh:
        fh.write(json.dumps(state, ensure_ascii=False))
    os.replace(tmp, STATE_PATH)


def cache_path(call_id):
    key = hashlib.sha256(call_id.encode("utf-8")).hexdigest()[:32]
    return os.path.join(CACHE_DIR, key + ".json")


def write_cache(call_id, text):
    if not os.path.isdir(CACHE_DIR):
        os.makedirs(CACHE_DIR)
    path = cache_path(call_id)
    tmp = path + ".tmp"
    with io.open(tmp, "w", encoding="utf-8") as fh:
        fh.write(json.dumps({"root": ROOT, "ts": time.time(), "text": text}, ensure_ascii=False))
    os.replace(tmp, path)


def take_cache(call_id):
    path = cache_path(call_id)
    try:
        with io.open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (IOError, OSError, ValueError):
        return None
    try:
        os.remove(path)
    except OSError:
        pass
    if data.get("root") != ROOT:
        return None
    try:
        if time.time() - float(data.get("ts", 0)) > CACHE_TTL:
            return None
    except (TypeError, ValueError):
        return None
    return data.get("text") or None


def prune_cache():
    if not os.path.isdir(CACHE_DIR):
        return
    now = time.time()
    for name in os.listdir(CACHE_DIR):
        path = os.path.join(CACHE_DIR, name)
        try:
            if now - os.path.getmtime(path) > CACHE_TTL:
                os.remove(path)
        except OSError:
            pass


# ---------------------------------------------------------------- 注入文本
def checkpoint_text(state):
    """三小节核心产物：① 当前目标与进度 ② 下一步计划 ③ 偏离提醒（提示级）。"""
    steps = int(state.get("steps", 0))
    minutes = int(max(0, time.time() - float(state.get("started_at", time.time()))) // 60)
    prog = progress()
    prog_text = ("{} / {} 项已结项（{}%）".format(prog[0], prog[1], prog[2])
                 if prog else "无可用真源（任务清单不可读）")

    lines = [
        "[锚点检查点 · 第 {} 步] 以下为磁盘真源（training/todo.md），不是对话摘要。".format(steps),
        "请在下一次回复中先输出「下一步建议」（三小节），再继续动作：",
        "",
        "① 当前目标与进度",
        "目标：{}".format(current_requirement()),
        "{}｜已执行 {} 次工具调用、会话 {} 分钟".format(prog_text, steps, minutes),
        "",
        "② 下一步计划",
        next_step(),
        "",
        "③ 偏离提醒",
        DEVIATION_HINT,
        BUDGET_NOTE,
    ]
    if steps >= BUDGET_STEPS:
        lines.append("消耗快于进度告警：已执行 {} 次工具调用（预算代理 {}），"
                     "若进度未同步推进，先回查真源再继续。".format(steps, BUDGET_STEPS))
    return "\n".join(lines)


# ---------------------------------------------------------------- 三模式
def payload():
    raw = sys.stdin.buffer.read() if hasattr(sys.stdin, "buffer") else sys.stdin.read()
    if isinstance(raw, bytes):
        raw = raw.decode("utf-8", "replace")
    try:
        data = json.loads(raw or "{}")
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def emit(text):
    if hasattr(sys.stdout, "buffer"):
        sys.stdout.buffer.write(text.encode("utf-8"))
        sys.stdout.buffer.flush()
    else:
        sys.stdout.write(text)
        sys.stdout.flush()


def interval():
    try:
        n = int(os.environ.get("DIMENSION_ANCHOR_INTERVAL", ""))
    except ValueError:
        n = DEFAULT_INTERVAL
    return max(MIN_INTERVAL, min(MAX_INTERVAL, n))


def disabled():
    return os.environ.get("DIMENSION_ANCHOR_PROBE", "") == "0"


def call_id_of(data):
    return str(data.get("tool_call_id") or data.get("call_id") or data.get("tool_use_id") or "")


def do_pre():
    """计数 +1；到 N 的倍数时算真源、按 call_id 缓存。不输出、不阻断工具。"""
    if disabled():
        return 0
    data = payload()
    state = load_state()
    state["steps"] = int(state.get("steps", 0)) + 1
    try:
        save_state(state)
    except (IOError, OSError) as exc:
        sys.stderr.write("anchor-probe state: {}\n".format(exc))
    try:
        prune_cache()
        if state["steps"] % interval() == 0:
            call_id = call_id_of(data)
            if call_id:
                write_cache(call_id, checkpoint_text(state))
    except (IOError, OSError, ValueError) as exc:
        sys.stderr.write("anchor-probe cache: {}\n".format(exc))
    return 0


def do_post():
    """命中缓存才输出 additionalContext；未命中静默（0 字节）。"""
    if disabled():
        return 0
    call_id = call_id_of(payload())
    if not call_id:
        return 0
    text = take_cache(call_id)
    if not text:
        return 0
    out = {"continue": True,
           "hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": text}}
    emit(json.dumps(out, ensure_ascii=False))
    return 0


def do_show():
    emit(checkpoint_text(load_state()) + "\n")
    return 0


def main(argv):
    mode = argv[1] if len(argv) > 1 else ""
    if mode == "pre":
        return do_pre()
    if mode == "post":
        return do_post()
    if mode == "show":
        return do_show()
    sys.stderr.write("usage: anchor-probe.py {pre|post|show}\n")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv))
    except Exception as exc:  # hook 永不阻断工具；错误只进 stderr
        sys.stderr.write("anchor-probe: {}\n".format(exc))
        sys.exit(0)
