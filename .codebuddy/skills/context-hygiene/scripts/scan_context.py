#!/usr/bin/env python3
"""上下文防腐扫描：机器可查项（A1-A7）。

只输出清单，不修改任何文件。退出码恒为 0（本脚本是报告工具，不是门禁）。

用法：
    python3 scan_context.py            # 文本清单
    python3 scan_context.py --json     # JSON
"""

import json
import os
import re
import sys
from collections import defaultdict

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", ".."))

# 以这些前缀开头的相对路径按仓库根解析；不存在即判「确定失效」
# 注意：common/ 故意不列入——它既可能是本仓目录，也可能是 C++ 参考仓的路径，判为待确认
ROOT_PREFIXES = (
    "docs/", ".codebuddy/", ".workbuddy/", "reports/", "server/", "component/",
    "protocol/", "resdata/", "tools/", "gamedata/", "testclient/", "context/",
)

# 命中即跳过：模板占位、协议头、含空格、家目录、纯文件名
SKIP_CHARS = ("{", "}", "*", "<", ">", "://", " ", "~", "...")

# 命中即跳过：占位路径（xxx / YYYY-MM-DD / path/to/ 等）
PLACEHOLDER_TOKENS = ("xxx", "yyy", "YYYY", "path/to/", "your-", "示例")

# 这些文件里的路径是举例而非真实引用，命中只报 P2 待确认
EXAMPLE_FILE_MARKERS = ("EXAMPLES.md", "EXPERIENCES.md", "-FORMAT.md", "/templates/", "/reference/", "/examples/")

# 编号引用所在行含这些词时，多为跨文件引用（如「硬规则第 10 条」），不判同文件不自洽
CROSS_FILE_HINTS = ("AGENTS", "硬规则", "全局", "skill", "Skill", "规范", "参见", "见 ")

# 未来态标注：出现这些词的同一行不判失效
FUTURE_MARKERS = ("待建", "拟放", "迁移后写入", "规划中", "后续补齐")

PATH_EXT_RE = re.compile(r"\.(md|json|yaml|yml|txt|py|sh|go|xml)$")
BACKTICK_RE = re.compile(r"`([^`\n]+)`")
MDLINK_RE = re.compile(r"\]\(([^)\n]+)\)")
RULE_REF_RE = re.compile(r"(规则\s*(\d+)|第\s*(\d+)\s*条|以上\s*(\d+)\s*条)")
ORDERED_RE = re.compile(r"^\s*(\d+)\.\s+\S")
TABLE_NO_RE = re.compile(r"^\|\s*(\d+)\s*\|")
DOCS_ROOT_PREFIXES = ("spec/", "review/", "reference/", "learnings/")
FRONTMATTER_RE = re.compile(r"\A---\n(.*?)\n---\n", re.S)


def walk_files() -> list:
    """返回扫描范围内的文件（相对仓库根）。"""
    out: list[str] = []
    if os.path.isfile(os.path.join(ROOT, "AGENTS.md")):
        out.append("AGENTS.md")
    for base in (".codebuddy/rules", ".codebuddy/agents", ".codebuddy/skills", "docs/spec"):
        d = os.path.join(ROOT, base)
        if not os.path.isdir(d):
            continue
        for dirpath, _dirs, files in os.walk(d, followlinks=True):
            for fn in files:
                if fn.endswith(".md"):
                    out.append(os.path.relpath(os.path.join(dirpath, fn), ROOT))
    if os.path.isfile(os.path.join(ROOT, "docs/README.md")):
        out.append("docs/README.md")
    return sorted(out)


def read(rel: str) -> str:
    try:
        with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
            return f.read()
    except (OSError, UnicodeDecodeError):
        return ""


def skill_names() -> set:
    names = set()
    d = os.path.join(ROOT, ".codebuddy/skills")
    for dirpath, _dirs, files in os.walk(d, followlinks=True):
        if "SKILL.md" not in files:
            continue
        names.add(os.path.basename(dirpath))
        m = FRONTMATTER_RE.match(read(os.path.relpath(os.path.join(dirpath, "SKILL.md"), ROOT)))
        if m:
            for line in m.group(1).splitlines():
                if line.startswith("name:"):
                    names.add(line.split(":", 1)[1].strip())
    return names


def is_candidate(s: str) -> bool:
    if any(c in s for c in SKIP_CHARS):
        return False
    if any(tok in s for tok in PLACEHOLDER_TOKENS):
        return False
    if not PATH_EXT_RE.search(s) or "/" not in s:
        return False
    return True


def is_example_file(rel: str) -> bool:
    return any(m in rel for m in EXAMPLE_FILE_MARKERS)


def resolve(src_rel: str, target: str) -> tuple:
    """返回 (判定说明, 是否存在)；无法判定时存在性为 None。"""
    t = target.split("#")[0].split("§")[0]
    if t.startswith("./") or t.startswith("../"):
        p = os.path.normpath(os.path.join(ROOT, os.path.dirname(src_rel), t))
        return "相对当前目录", os.path.exists(p)
    if t.startswith(ROOT_PREFIXES):
        return "仓库根", os.path.exists(os.path.join(ROOT, t))
    if t.startswith(DOCS_ROOT_PREFIXES):
        return "docs 根", os.path.exists(os.path.join(ROOT, "docs", t))
    p = os.path.normpath(os.path.join(ROOT, os.path.dirname(src_rel), t))
    if os.path.exists(p):
        return "相对当前目录", True
    return "无明确基准", None


def scan_refs(files: list) -> list:
    """A1 + A3：悬空路径引用 / 模板路径失效。"""
    findings = []
    for rel in files:
        text = read(rel)
        if not text:
            continue
        example = is_example_file(rel)
        for lineno, line in enumerate(text.splitlines(), 1):
            if any(mk in line for mk in FUTURE_MARKERS):
                continue
            targets = BACKTICK_RE.findall(line) + MDLINK_RE.findall(line)
            for raw in targets:
                if not is_candidate(raw):
                    continue
                basis, exists = resolve(rel, raw)
                if exists is False:
                    sev = "P2" if example or basis == "无明确基准" else "P0"
                    note = f"确定失效（{basis}）" if basis != "无明确基准" else "待确认（无明确基准）"
                    if example:
                        note += "；示例/模板文件，需人工确认"
                    findings.append({
                        "check": "A1", "severity": sev,
                        "file": rel, "line": lineno, "target": raw, "note": note,
                    })
                elif exists is None:
                    findings.append({
                        "check": "A1", "severity": "P2", "file": rel, "line": lineno,
                        "target": raw, "note": "待确认（无明确基准）",
                    })
    return findings


def scan_agent_skills(files: list, names: set) -> list:
    """A2：agent frontmatter 声明的 skill 不存在。"""
    findings = []
    for rel in files:
        if "/agents/" not in rel:
            continue
        m = FRONTMATTER_RE.match(read(rel))
        if not m:
            continue
        for line in m.group(1).splitlines():
            if not line.startswith("skills:"):
                continue
            for raw in line.split(":", 1)[1].split(","):
                name = raw.strip()
                if name and name not in names:
                    findings.append({
                        "check": "A2", "severity": "P0", "file": rel, "line": 1,
                        "target": name, "note": "frontmatter 声明的 skill 不存在",
                    })
    return findings


def scan_numbering(files: list) -> list:
    """A4：交叉引用编号与同文件有序列表最大编号比对。"""
    findings = []
    for rel in files:
        lines = read(rel).splitlines()
        if not lines:
            continue
        max_no = 0
        for ln in lines:
            om = ORDERED_RE.match(ln) or TABLE_NO_RE.match(ln)
            if om:
                max_no = max(max_no, int(om.group(1)))
        for lineno, line in enumerate(lines, 1):
            if any(h in line for h in CROSS_FILE_HINTS):
                continue
            for m in RULE_REF_RE.finditer(line):
                ref = int(m.group(2) or m.group(3) or m.group(4))
                if max_no and ref > max_no:
                    findings.append({
                        "check": "A4",
                        "severity": "P2" if is_example_file(rel) else "P1",
                        "file": rel, "line": lineno,
                        "target": m.group(0),
                        "note": f"引用编号 {ref} 超过同文件有序列表最大编号 {max_no}",
                    })
    return findings


def scan_index(files: list) -> list:
    """A5：docs/spec 与 docs/README.md 双向覆盖。"""
    findings = []
    index_rel = "docs/README.md"
    if not os.path.isfile(os.path.join(ROOT, index_rel)):
        return findings
    index_text = read(index_rel)
    for rel in files:
        if not rel.startswith("docs/spec/"):
            continue
        if os.path.basename(rel) not in index_text and rel not in index_text:
            findings.append({
                "check": "A5", "severity": "P2", "file": rel, "line": 0,
                "target": index_rel, "note": "规范文件未出现在 docs/README.md（缺条目）",
            })
    for lineno, line in enumerate(index_text.splitlines(), 1):
        for link in BACKTICK_RE.findall(line) + MDLINK_RE.findall(line):
            if any(c in link for c in SKIP_CHARS) or not link.endswith(".md"):
                continue
            if not link.startswith(("spec/", "review/", "reference/", "learnings/", "./")):
                continue
            t = link[2:] if link.startswith("./") else link
            if not os.path.isfile(os.path.join(ROOT, "docs", t)):
                findings.append({
                    "check": "A5", "severity": "P1", "file": index_rel, "line": lineno,
                    "target": link, "note": "索引内路径目标不存在",
                })
    return findings


def scan_thresholds(files: list) -> list:
    """A6 目录文件数 + A7 SKILL.md 行数。"""
    findings = []
    counts = defaultdict(int)
    for rel in files:
        counts[os.path.dirname(rel)] += 1
    for d, n in sorted(counts.items()):
        if n > 15:
            findings.append({
                "check": "A6", "severity": "P2", "file": d, "line": 0,
                "target": str(n), "note": f"目录 .md 文件数 {n} > 15（整理触发线）",
            })
    for rel in files:
        if os.path.basename(rel) != "SKILL.md":
            continue
        n = len(read(rel).splitlines())
        if n > 100:
            findings.append({
                "check": "A7", "severity": "P2", "file": rel, "line": 0,
                "target": str(n), "note": f"SKILL.md {n} 行 > 100（write-a-skill 约定）",
            })
    return findings


def main() -> int:
    files = walk_files()
    names = skill_names()
    findings = (
        scan_refs(files)
        + scan_agent_skills(files, names)
        + scan_numbering(files)
        + scan_index(files)
        + scan_thresholds(files)
    )
    if "--json" in sys.argv:
        print(json.dumps({"scanned": len(files), "findings": findings}, ensure_ascii=False, indent=2))
        return 0

    by_check = defaultdict(list)
    for f in findings:
        by_check[f["check"]].append(f)
    print(f"扫描文件 {len(files)} 个，发现 {len(findings)} 条\n")
    titles = {
        "A1": "A1 悬空路径引用 / 模板路径失效",
        "A2": "A2 agent frontmatter skills 声明失效",
        "A4": "A4 交叉引用编号不自洽",
        "A5": "A5 INDEX 双向覆盖缺口",
        "A6": "A6 目录文件数超阈值",
        "A7": "A7 SKILL.md 超 100 行",
    }
    for check in sorted(by_check):
        items = by_check[check]
        print(f"## {titles.get(check, check)}（{len(items)}）")
        for f in items:
            loc = f"{f['file']}:{f['line']}" if f["line"] else f["file"]
            print(f"  [{f['severity']}] {loc} -> {f['target']}  {f['note']}")
        print()
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:
        # 输出被 head 等截断时静默退出
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        sys.exit(0)
