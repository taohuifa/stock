# Errors

命令失败、校验失败与集成错误。

---

## [ERR-20261124-001] news103/chk.py

**Logged**: 2026-11-24T15:40:00+08:00
**Priority**: medium
**Status**: resolved
**Area**: tests

### Summary
增量 patch 后独立校验器报 8 个 FAIL，其中 6 个是校验器期望值写错，2 个是产物真实缺陷（多空行 + "第 3 版"字样）。

### Error
```
8 个 FAIL：重复拼接、前缀比较、切片正则、href 白名单范围、C9 多余空行、"第 3 版"字样
```

### Context
- 校验器把「新增区 href 只校验协议」错写成「全篇 href 必须在白名单」，误判 6 项。
- 产物 C9 插入多一个空行导致剥离后文本差 1 字符；文案含「第 3 版」易被误读为新版本。
- 后续又发现 C9 暴露脚本路径与接口名（news101/all.json、data_quote），违反 docs/04 §6。

### Suggested Fix
FAIL 先分类「产物缺陷 vs 校验器期望值错误」；href 白名单只校验新增区；新增内容统一走中性化替换表（接口名/脚本路径 → 中性表述）；加守卫断言防回归。

### Metadata
- Reproducible: yes
- Related Files: .workbuddy/tmp/news103/patch.py, .workbuddy/tmp/news103/chk.py, docs/spec/06-incident-lessons.md（AK 节）
- Pattern-Key: tests.validator-expectation-mismatch
- Recurrence-Count: 1
- First-Seen: 2026-11-24
- Last-Seen: 2026-11-24

### Resolution
- **Resolved**: 2026-11-24T15:42:00+08:00
- **Notes**: 修源脚本 + 重跑生成 + 加守卫，校验 164 PASS / 0 FAIL；教训写入 docs/06 AK 节。

---

## [ERR-20261124-002] user-requested-feature

**Logged**: 2026-11-24T16:01:00+08:00
**Priority**: high
**Status**: pending
**Area**: config

### Summary
用户连续两次催促「太慢了」，要求解释分析流程与是否有 skill；当前每期重复读 10 份规范文档 + 收尾校验循环导致启动与交付延迟。

### Error
```
老大：你速度太慢，这么久都没输出报告，1 小时了，什么问题
老大：你的数据不是最新的，赶紧拉取最新数据分析
老大：你当前是按照什么流程分析股票，有 skill 吗，太慢了
```

### Context
- 每期按 AGENTS.md §2 顺序读完 docs/05→01→07→02→03→04→06（+条件读 09），文档累计长。
- 同日第 3 次触发仍走完整复核链，未第一时间交付已落盘产物。
- 被质疑时未即时重拉最新数据，先用既有数据解释。

### Suggested Fix
建一页流程速查卡（LRN-20261124-003）；重复触发走三分法轻量分支；先交付后校验；质疑即取数。

### Metadata
- Reproducible: yes
- Related Files: AGENTS.md, docs/README.md, docs/learnings/LEARNINGS.md
- See Also: LRN-20261124-001, LRN-20261124-002, LRN-20261124-003
- Pattern-Key: workflow.startup-overhead
- Recurrence-Count: 3
- First-Seen: 2026-11-24
- Last-Seen: 2026-11-24

---

## [ERR-20261202-001] report-builder
**Logged**: 2026-12-02T12:1x+08:00
**Priority**: medium
**Status**: resolved
**Area**: backend
### Summary
晨报生成脚本首跑 KeyError: 'source'（字典键为 s），另两处手工补录新闻时间未按原文校对、URL 经 html.escape 前又手工替换 & 造成 &amp;amp; 双重转义。
### Details
A() 记录字段为 t/u/s/ts/topic/brief/impact，article_html 取了 x['source']；无原始 URL 的检索结果时间凭印象填了 ts；esc(u.replace('&','&amp;')) 二次转义。
### Suggested Fix
字段名单例化；结构化检索结果的时间一律用 datetime(...tzinfo=TZ).timestamp() 从原文时点换算；html.escape 单独处理 &，禁止预先替换。
### Metadata
- Reproducible: yes
- Pattern-Key: build.key-mismatch
- Recurrence-Count: 1
### Resolution
- Resolved: 2026-12-02
- Notes: 一轮 patch 修完，官方 70/0 + 独立 18/0 复验通过。
---

## 2026-12-03 · 组装期：废止词字面残留 + 补充说明结论泄漏
### Summary
`build.py` 把已知库展示项「三档概率」原样写进补充说明，命中 `check.py` BAN 词「三档」；另有一条新闻「市场含义」写出「MINIMAX-W 本期看涨」，违反「补充说明零结论」。独立校验器还有 4 处写错：把 A 节 `id="stat"` 写成 `stats`、六格用 `class="stat-g"` 却按 `class="stat"` 计数、`href` 未做 `html.unescape` 导致 `&amp;` 误判为不可追溯、统计值正则写成 `<div class="num">`。
### Details
展示字符串直接复用了历史术语；新闻 impact 字段撰写时把主报告结论带进了外部信息报告；校验器未先读产物实际 DOM 结构就假定 class/id 名称。
### Suggested Fix
① 废止术语只留在 `docs/` 历史说明，报告展示层一律用「已废止」中性表述；② 补充说明 impact 只允许写「市场含义 / 不参与方向判断」，禁止出现具体标的 + 方向词；③ 独立校验器先打印一次真实 `<details>` / class 列表再写断言，外链比对统一 `html.unescape` 后再做集合匹配。
### Metadata
- Reproducible: yes
- Pattern-Key: build.banned-word-and-conclusion-leak
- Recurrence-Count: 1
### Resolution
- Resolved: 2026-12-03
- Notes: 一轮增量 patch 修完 2 处产物缺陷 + 4 处校验器写错，重建后官方 70/0、独立 21/22（唯一 FAIL 为校验器把 A 节说明卡误判为结论卡）。
---

## [ERR-20261204-001] stock-decision-brief-check

**Logged**: 2026-12-04T10:20:00+08:00
**Priority**: medium
**Status**: pending
**Area**: tests

### Summary
官方 `check.py` 主报告首轮 62 PASS / 8 FAIL：数据基准位置判定与废止词字面。

### Error
FAIL G2.basis_before_cards / G2.basis_has_取数时间 / 官方卖空 / T−1 / T+2 / 结论对应的目标日；FAIL BAN.方向分布 / BAN.三档

### Context
- 校验器用 `i_card = s.find('class="card"')` 判定「第一张卡」，主报告的 `market-brief` 卡若也叫 `class="card"` 且排在 basis 之前，会把切片窗口截空 → 5 项 basis 关键词全 FAIL。处置：market-brief 改用 `class="mbcard"`（CSS 与 .card 共用），并把 basis 块移到 header 之后、所有 card 之前。
- 规范冲突说明里写「三档方向分布」「旧式三档百分比已废止」，命中 BAN 字面（校验器按裸字符串查，不区分是引用还是使用）。处置：统一改写为「百分比分档」「旧版写法」。

### Suggested Fix
写生成脚本时把「解释旧规范的措辞」也纳入废止词白名单检查；主报告首个通用卡片不要占用 `class="card"`，或把 basis 放进该卡之前。

### Metadata
- Reproducible: yes
- Related Files: ~/.workbuddy/skills/stock-decision-brief/scripts/check.py, .workbuddy/tmp/news1204/gen.py
- See Also: LRN-20261204-001
- Pattern-Key: tests.validator-string-match
- Recurrence-Count: 1

## 2026-12-04 15:0x zoneinfo 缺 tzdata
- 现象：Windows 版 Python 3.13 调 ZoneInfo('Asia/Hong_Kong') 抛 ZoneInfoNotFoundError（无 tzdata 包），整段辅助脚本中断。
- 修正：财经时间戳统一用固定 datetime.timezone(timedelta(hours=8)) 换算 HKT（UTC+8，无 DST），不依赖系统 tzdata。

## [ERR-20261208-001] make2_script_string_replace

**Logged**: 2026-12-08T14:2x+08:00
**Priority**: low
**Status**: resolved
**Area**: tooling

### Summary
由首版 build.py 精确替换生成 build2.py 时，4 处 rep() 断言 MISS，均为把「行内文本」误写成「带首尾引号的 Python 字符串字面量」。

### Error
AssertionError: MISS jump_expert / D2a / D2b / D5

### Context
- 目标：同日增量重算复用上期版式 + 数据脚本，靠精确字符串替换生成新脚本。
- 失败原因：替换 old 写成带引号边界的整段字面量，而原文该文本位于长字符串内部或行首带 S.append 前缀；4 次试错各耗一次执行。

### Suggested Fix
优先替换**裸文本片段**（不含引号边界）；仅当确实要替换整行语句时才带完整字面量。替换脚本每条带 tag + assert，能快速定位 MISS 项。

### Resolution
- **Resolved**: 2026-12-08T14:2x+08:00
- **Notes**: 4 处改裸文本后 19/19 替换全命中，产物一次生成成功。

### Metadata
- Reproducible: yes
- Related Files: .workbuddy/tmp/news1208b/make2.py
- Pattern-Key: tooling.string-replace-miss
- Recurrence-Count: 1

---


## [ERR-20261213-001] skill-name-alias
**Logged**: 2026-12-13T15:01:00+08:00
**Priority**: low
**Status**: resolved
**Area**: config
### Summary
挂载技能名 selfimprovingagentbyhutingyu 无法被 Skill 工具解析，实际注册名为 self-improving-agent-cn，目录为 ~/.workbuddy/skills/selfimprovingagentbyhutingyu__skillhub/。
### Error
Can not find skill: selfimprovingagentbyhutingyu
### Context
自动化 prompt 以 @skill:selfimprovingagentbyhutingyu 挂载；Skill 工具按 SKILL.md 的 frontmatter name 与目录名解析，不接受安装目录别名。
### Suggested Fix
遇「skill 名找不到」先读 ~/.workbuddy/skills/*__skillhub/SKILL.md 的 frontmatter name，再直接 Read 该文件加载内容；不重复尝试别名。
### Metadata
- Reproducible: yes
- Pattern-Key: config.skill-alias-mismatch
- Recurrence-Count: 1
### Resolution
- **Resolved**: 2026-12-13T15:02:00+08:00
- **Notes**: 直接 Read SKILL.md 完成加载，主任务未受影响。
---
