# Learnings

股票晨报工作区的修正、洞察与更优做法。

**类别**: correction | insight | knowledge_gap | best_practice

---

## [LRN-20261124-001] correction

**Logged**: 2026-11-24T16:01:00+08:00
**Priority**: critical
**Status**: pending
**Area**: docs

### Summary
报告已落盘却卡在收尾自检循环，交付动作被中断，老大 30 分钟看不到文件。

### Details
11/24 同日第 3 次触发：两份 HTML 15:42 已最终落盘并通过初轮校验，但之后反复修校验器期望值（6 个）、修文案泄漏、中性化接口名重跑（147→164 PASS），最后一步 present_files 被中断，一直没交付。老大连续两次催「1 小时没输出报告」「速度太慢」。根因是把「交付」排在「收尾校验」之后，且校验失败先怀疑产物而不是先归因校验器本身。

### Suggested Action
1. 收尾顺序改为**先交付、后校验**：产物落盘立刻 present_files，再跑校验；发现问题另发增量版。
2. 校验 FAIL 第一步强制分类「产物缺陷 vs 校验器期望值写错」，参照上版 chk.py 口径，禁止连改 3 轮以上不回头。
3. 同日重复触发禁止重跑全维度管线，走轻量增量（docs/01 §3 三分法 + 06 AL 节）。

### Metadata
- Source: user_feedback
- Related Files: docs/spec/06-incident-lessons.md（AL 节）, .workbuddy/automations/automation-1788871447907/memory.md
- Tags: 交付顺序, 校验循环, 速度, 重复触发
- Pattern-Key: workflow.delivery-blocked-by-validation
- Recurrence-Count: 2
- First-Seen: 2026-11-24
- Last-Seen: 2026-11-24

---

## [LRN-20261124-002] best_practice

**Logged**: 2026-11-24T16:01:00+08:00
**Priority**: high
**Status**: pending
**Area**: docs

### Summary
被质疑时先回查交付物原句；用户说数据不新要立刻重拉一轮，而不是解释。

### Details
老大质疑「智谱开盘涨后面跌，你还认为涨」+「你的数据不是最新的」。正确处置：① 先回查主报告原句——智谱是 41/30/29 方向分布、卡内明写「不是看涨结论」，质疑对象不存在，不顺着隐含前提作答；② 立刻重拉 15:55 HKT 五类通道最新读数，如实标注盘中快照非 final、美股未开盘、卖空 T−1、南向定值未落地的缺口；③ 把质疑复核与最新读数纯加法回写交付物 C10，不改三档、不抛替代数字。

### Suggested Action
固化到 docs/06 AL 节（已完成）：质疑 → 前提校验 → 即时取数 → 缺口声明 → 纯加法回写 → 四问不改档说明。

### Metadata
- Source: user_feedback
- Related Files: docs/spec/03-conclusion-discipline.md（§5）, docs/spec/06-incident-lessons.md（AL 节）
- Tags: 前提校验, 最新数据, 缺口声明, 四问
- Pattern-Key: workflow.challenge-precheck
- Recurrence-Count: 1
- First-Seen: 2026-11-24
- Last-Seen: 2026-11-24

---

## [LRN-20261124-003] insight

**Logged**: 2026-11-24T16:01:00+08:00
**Priority**: medium
**Status**: promoted
**Promoted**: skill stock-decision-brief + AGENTS.md §2
**Area**: docs

### Summary
老大问「分析流程是什么、有 skill 吗、太慢了」——流程分散在 AGENTS.md + docs/，缺一页速查导致每期重复读 10 份文档、显得慢。

### Details
工作区流程入口是 AGENTS.md §2（顺序必读 docs/05→01→07→02→03→04→06→条件读 09），执行 skill 是 daily-financial-news，数据通道是 westock-mcp + neodata。但「读什么、为什么读、哪一步能跳过」没有一页式速查，每期开工会顺序读完 10 份长文档，用户感知为慢。

### Suggested Action
在 docs/ 下建一页「流程速查卡」（一屏内）：入口 → 必读顺序 → 三分法分支（全新一期/同日增量/轻量复核）→ 交付前置动作；已被 docs/06 AL 节部分覆盖，后续合并到 README 索引页，避免多处漂移。

### Metadata
- Source: user_feedback
- Related Files: AGENTS.md, docs/README.md
- Tags: 流程速查, 启动开销, 一页卡
- Pattern-Key: workflow.startup-overhead
- Recurrence-Count: 1
- First-Seen: 2026-11-24
- Last-Seen: 2026-11-24

---

## [LRN-20261124-004] correction

**Logged**: 2026-11-24T16:10:00+08:00
**Priority**: critical
**Status**: promoted
**Promoted**: docs/spec/10-signal-scoring.md + skill stock-decision-brief G3
**Area**: docs

### Summary
三档概率（涨/平/跌）+「最高档未过半不构成结论」+「什么情况下算错」被老大否定：只有数值没有结论。

### Details
老大原话：「不要『什么情况下算错』，我要的置信度，什么判断标准，当前都是数值，没有结论」。旧口径为了防过度自信，把结论稀释成方向分布，结果用户拿不到可执行判断。改为业内多因子打分：六因子 −2~+2 判据 → 合成分 S → 方向闸 + 一致闸 → 置信度（方向强度 / 一致度 / 数据完整度）→ 风险封顶 → 高/中/低档，并按档位命中率校准。防过度自信改由「封顶层 + 完整度」承担，而不是拒绝下结论。

### Suggested Action
每张个股卡必须有结论 + 置信度 + 判断标准表；校验断言 0 处「三档」「算错」残留。

### Metadata
- Source: user_feedback
- Related Files: docs/spec/10-signal-scoring.md, docs/spec/03-conclusion-discipline.md, C:/Users/yutazhuang/.workbuddy/skills/stock-decision-brief/SKILL.md
- Pattern-Key: workflow.no-actionable-conclusion
- Recurrence-Count: 2
- First-Seen: 2026-11-05
- Last-Seen: 2026-11-24

---

## [LRN-20261124-005] correction

**Logged**: 2026-11-24T16:30:00+08:00
**Priority**: high
**Status**: promoted
**Promoted**: docs/10 §0/§1/F3 + scripts/score.py
**Area**: docs

### Summary
单一读数（「南向日增是唯一正向」）不能直接当方向理由，必须与同期反向力量比较后给净信号与次日含义；数据时点必须置顶。

### Details
老大指出「南向日增能决定看涨吗？应该是南向日增大于流出，明日大概率利好之类的信号」。F3 判据改为南向加仓额 / 主力净流出的覆盖倍数（≥1.5 倍才 +1），并注明 T+2 口径只能减缓跌势；理由改为主驱动 / 对冲因素 / 净判断三段式，由脚本按因子信号自动拼装。报告开头固定「数据基准」块。

### Metadata
- Source: user_feedback
- Pattern-Key: workflow.no-actionable-conclusion
- See Also: LRN-20261124-004
- Recurrence-Count: 3
- Last-Seen: 2026-11-24

---

## [LRN-20261126-001] knowledge_gap

**Logged**: 2026-11-26T10:20:00+08:00
**Priority**: high
**Status**: pending
**Area**: config

### Summary
一键脚本按日历 +1 生成目标交易日，未接交易日历 → 遇到 11/26 美股感恩节休市会写出不存在的目标日。

### Details
run.py / score.py 的 target 由行情日期直接 +1 天得出，卡片基准块因此写「美股 2026-11-26 收盘」。但官方交易日历显示 11/26 isTrading=false（感恩节）、11/27 才开市，且卡片理由段也带 2026-11-26 字样。本期按官方日历人工校正时点标注（含一览表与美股三卡内文字），未改动任何分数、结论与统计数字。

**复发记录（连续第三期同一坑）**：11/26 首版 → 11/27 10:30 首版 → 11/27 14:18 同日第 2 版，三次都由人工按官方日历校正，共 3 处时点标注；每次都只改标注、不动分数 / 结论 / 统计。官方日历已反复确认：美股 11/26 休市、11/27 开市、11/28–29 休市、11/30 开市；港股下一交易日 11/30 与脚本一致。说明这是**系统性配置缺口**，不是偶发手滑，符合提升条件（Recurrence-Count ≥3、跨 2 个任务日、30 天窗口内）。

### Suggested Action
把 data_trade_calendar 接入 fetch.py，target 取「基准日之后的第一个 isTrading=true」；港股 / 美股分别按各自市场日历判定。在此之前，每期开工必须跑一次三市场交易日历双查，并人工核对基准块目标日。**建议提升到项目 AGENTS.md / docs/02 的开工检查项**，并把该缺口列入下一轮脚本改造清单。

### Metadata
- Source: error
- Related Files: ~/.workbuddy/skills/stock-decision-brief/scripts/fetch.py, scripts/score.py, docs/spec/10-signal-scoring.md §0
- Tags: 交易日历, 目标日, 休市, 时点口径
- Pattern-Key: config.missing-trading-calendar
- Recurrence-Count: 3
- First-Seen: 2026-11-26
- Last-Seen: 2026-11-27
- See Also: 2026-11-27 当日日志「交易日校正连续第三期同一坑」

---

## [LRN-20261127-002] error

**Logged**: 2026-11-27T15:02:00+08:00
**Priority**: high
**Status**: pending
**Area**: data-provenance

### Summary
把「本轮没有调用该接口」写成了「接口返回空」，等于凭空制造一条数据缺口声明。

### Details
14:45 估值补充稿在缺口声明里写「谷歌机构评级接口返回空」，但本轮工具调用只覆盖了 `data_rating hk00700 / hk00005 / usNVDA.OQ`，从未调用 `usGOOGL.OQ`。补查后该接口实际返回完整月度评级（74 家评级 / 64 家预测机构 / 11 月买入+增持 88.9%，股价同期 357.37→273.10 美元），不仅不空，还构成「评级未跟随价格下修」的反身性反向证据。若未拦截，报告会同时漏掉一条真实证据并写入一条虚假缺口。

### Suggested Action
缺口声明必须逐条对应一次**已实际发生**的查询：写「接口返回空」前先确认调用记录里存在该 code；未调用的写「本轮未查询 / 未取得」，或直接补查。生成脚本里凡涉及「空 / 无数据 / 不支持」的措辞，交付前用真实调用清单逐条对账。勘误说明不要回引原错误措辞的原文，避免正文检索再次把它当成有效缺口。

### Metadata
- Source: error
- Related Files: .workbuddy/tmp/news2715/build_valuation.py, reports/daily/2026-11-27-财经晨报.html, reports/daily/2026-11-27-财经晨报-补充说明.html, docs/spec/03-conclusion-discipline.md
- Tags: 数据出处, 缺口声明, 未查询, 口径
- Pattern-Key: data.unqueried-as-empty
- Recurrence-Count: 1
- First-Seen: 2026-11-27
- Last-Seen: 2026-11-27
- See Also: 2026-11-27 当日日志「14:57 同日第 3 版」自查勘误条

---

## [LRN-20261127-003] error

**Logged**: 2026-11-27T15:25:00+08:00
**Priority**: high
**Status**: pending
**Area**: process

### Summary
按对话记忆里的文件状态去改交付物，实际磁盘基线已被另一流程改写，差点把 15:03 轻量复核版的增量内容全文覆盖掉。

### Details
上一轮交付的是 14:57「同日第 3 版」，但 15:03 有另一流程写入「同日第 4 版 · 轻量复核」（累计 277 项入报、新增 4 篇原文、窗口至 15:06）。本轮若沿用 v3 的全量重建脚本，会静默丢掉这批增量，并把累计项数退回 273。发现方式是脚本封面版本正则断言失败 → 回读磁盘文件才发现基线不同。

### Suggested Action
1. 每次改交付物前，先 `Read` / 读磁盘确认当前 header 版本号、取数时点、累计项数，与对话记忆比对；不一致就以磁盘为准并显式记录。
2. 结构类改动（搬章节、合入卡片）优先「外科手术」：整段替换目标区块 + 删旧区块 + 精确文本替换，而不是全文重建；只在全新一期才全文重建。
3. 基线快照先备份到当期 tmp 目录，若脚本失败需从备份恢复后再重跑，避免二次执行重复插入。
4. Windows 下 `ls` 字节数会比 Python 文本重编码多出 CRLF 行数，别把换行差误判成并发覆盖。

### Metadata
- Source: error
- Related Files: .workbuddy/tmp/news2717/build_merge.py, .workbuddy/tmp/news2717/verify_v5.py, reports/daily/2026-11-27-财经晨报.html
- Tags: 基线漂移, 并发写入, 交付物唯一结论, 结构改动
- Pattern-Key: process.stale-deliverable-baseline
- Recurrence-Count: 1
- First-Seen: 2026-11-27
- Last-Seen: 2026-11-27
- See Also: 2026-11-27 当日日志「15:12 同日第 5 版」基线漂移条

---

## [2026-11-27] 交易日历应接入取数与打分脚本（重复模式，第 4 次）
- **类别**: best_practice / knowledge_gap
- **Pattern-Key**: target-date-must-skip-non-trading-days
- **Recurrence-Count**: 4（11/26 首版、11/26 14:33、11/27 10:25、11/27 15:03）
- **现象**: `score.py` 用 `next_weekday` 推算美股目标日，感恩节休市日 11/26 被当成目标交易日；每期靠人工查官方交易日历后校正 7 处时点标注（basis / 3 张卡 px+reason / sum 表），分数与结论不变。
- **为何重要**: 时点标注错误会让「结论对应的目标日」指向一个不存在的交易日，属口径硬伤；人工校正每期耗时且易漏。
- **建议修复**: 在 `fetch.py` 取回港/美交易日历并由 `score.py` 按 `kind` 选下一个 `isTrading=true` 的目标日；`check.py` 增加「目标日必须是交易日」断言。需老大批准后改脚本（改代码前先论证价值）。
- **See Also**: `.workbuddy/memory/2026-11-27.md` 第 4 版条目、`.workbuddy/automations/automation-1788871447907/memory.md` 11/26–11/27 各版。

## [2026-11-27] 校验 FAIL 先分类「产物缺陷」还是「校验器期望值写错」
- **类别**: best_practice
- **Pattern-Key**: classify-check-fail-before-patching
- **现象**: 本轮独立校验 3 项 FAIL，其中 1 项是校验器把 `span.badge` 期望写成 0、1 项把「带时点标签的历史口径」当裸口径；只有 2 项是真实产物缺陷（incbar 写了已废止词字面、D7 未标时点）。
- **规则**: 先定位命中上下文再决定改交付物还是改校验器；只改校验器时不得顺手改交付物，避免制造 BEFORE≠AFTER。修复总数控制在一轮。

## [LRN-20261130-001] best_practice

**Logged**: 2026-11-30T14:35:00+08:00
**Priority**: medium
**Status**: pending
**Area**: docs

### Summary
组装晨报 HTML 时，规范冲突说明与 CSS 复用是 check.py 的三个隐性 FAIL 来源。

### Details
① 在报告里解释「自动化 prompt 与现行规范冲突」时，若写出「三档」「方向分布」字面，会触发 check.py 的 BAN 校验（校验器按字面全局扫描，不区分是正文结论还是元说明）→ 改用「旧版百分比方向档」。② 复用上一期 <style> 后又拼上 cards_fragment.html 自带的 <style>，会触发 STRUCT.no_dup_card_css（上期 CSS 已含 sdb 全套卡片样式）→ 只取上期 CSS。③ 免责里写「0 script/iframe/link/img/@import」这类说明文字会被统计成真实外部导入 → 改写成「外部样式导入」。

### Suggested Action
写 build.py 时把元说明与校验器禁用词表解耦；生成脚本用 `%s` 格式化时按元组参数个数逐一核对（本期两次 not enough arguments for format string，均为占位符比参数多 1）。

### Metadata
- Source: error
- Pattern-Key: docs.validator-ban-word
- Recurrence-Count: 1

---

## [LRN-20261130-001] best_practice

**Logged**: 2026-11-30T15:0x+08:00
**Priority**: medium
**Status**: pending
**Area**: docs

### Summary
描述旧规范时不要逐字引用已废止术语，否则触发字面级禁用词校验；校验脚本字段名须从产物实测，不能凭记忆猜。

### Details
本版在「规范冲突说明」里原样写了已废止的旧术语，官方 check.py 判 BAN 两条 FAIL；另独立校验脚本把 scored.json 的结论字段猜成顶层键，实际在 result 子对象内，导致校验中断。两者都是「凭记忆写」而非「读产物」。

### Suggested Action
① 规范冲突段落用中性转述（如「旧版百分比档」）；② 写校验器前先打印真实 JSON 的 keys；③ 生成后先跑字面校验。

### Metadata
- Source: error
- Related Files: .workbuddy/tmp/news1130b/patch2.py, .workbuddy/tmp/news1130b/fix_and_verify.py
- Tags: banned-terms, schema-guess, verification
- Pattern-Key: docs.banned-term-literal
- Recurrence-Count: 1
- First-Seen: 2026-11-30
- Last-Seen: 2026-11-30

## [LRN-20261204-001] best_practice

**Logged**: 2026-12-04T10:20:00+08:00
**Priority**: high
**Status**: pending
**Area**: docs

### Summary
晨报生成脚本必须断言「已定义的内容常量确实插进了 HTML 模板」与「分类值全部落在主题白名单内」，否则统计数字会与产物不一致。

### Details
本期 `gen.py` 定义了 QUICK（8 条要闻速览）与 `quick_html()`，统计第六格按 qcount=8 实算，但模板里忘了 `%(quick)s` 占位符 → 主报告零速览、统计却写 122 项；另有 3 篇汇丰摘要的 topic 写成 `'汇丰'`，不在 TOPIC_ORDER 六主题白名单内，B 节只渲染 53 篇而口径写 56 篇。两处都是「数据层与呈现层脱节」，官方 check.py（只查结论卡）全部 PASS，靠独立交叉校验才抓到。

### Suggested Action
生成脚本收尾处加两条断言：① 每个对外声明的计数（`qcount` / `bcount` / `ecount` / `gcount`）必须在最终 HTML 中按 class 计数相等；② 所有 `topic` 值必须 ∈ `TOPIC_ORDER`，否则直接 raise。并把这两条写进当期独立校验清单。

### Metadata
- Source: error
- Related Files: .workbuddy/tmp/news1204/gen.py, reports/daily/2026-12-04-财经晨报.html
- Tags: report-generation, count-drift, template-placeholder
- Pattern-Key: docs.count-render-drift
- Recurrence-Count: 1

## 2026-12-04 补充说明留痕禁止复述结论 [correction]
- 现象：第 2 版在补充说明 D8 版本留痕里写「智谱 看涨66 → 震荡41 …」逐卡对照，违反 G6/§5.2「独立报告不得含任何结论」，独立交叉校验抓到。
- 规则：过程留痕只写「哪些卡整卡替换 / 哪些读数未变 / 公式是否改动」，逐卡方向与数值一律写「以主报告为准，本文件不复述」。
- 适用：同日多版本增量重算、校准表、校准对照、版本留痕等所有补充说明段落。


## [LRN-20261209-001] best_practice

**Logged**: 2026-12-09T09:48:00+08:00
**Priority**: medium
**Status**: pending
**Area**: docs

### Summary
用全局字符串替换把上期构建脚本改成当期时，日期替换会误伤 PREV_MAIN / PREV_SUPP 的「上期报告」路径。

### Details
make1209.py 先做 PREV 路径 12-07→12-08 的精确替换，随后又跑全局 2026-12-08-财经晨报 → 2026-12-09-财经晨报，把刚改好的 PREV_MAIN 一并改成 12/09，导致 build.py 读不到上期 CSS 与专家卡切片（FileNotFoundError）。处置＝全局替换之后，把 PREV_MAIN / PREV_SUPP 两行强制写回上一期日期；或改为只替换互链与标题处的字符串、不碰变量定义行。

### Suggested Action
生成脚本里把「路径变量」与「正文文案」两类日期替换分开，并在写盘前断言 PREV_MAIN != MAIN 且 os.path.exists(PREV_MAIN)。

### Metadata
- Source: error
- Related Files: .workbuddy/tmp/news1209/make1209.py, .workbuddy/tmp/news1209/build.py
- Tags: build, string-replace, prev-path
- Pattern-Key: build.prev_path_overwritten
- Recurrence-Count: 1

---

## [LRN-20261209-001] best_practice
**Logged**: 2026-12-09T10:02:00+08:00
**Priority**: medium
**Status**: pending
**Area**: docs
### Summary
同日多版晨报复用上期生成脚本时，档位字段是 scored.json result.band 而非 result.tier；专家卡切片已含 EXPERT_NEW，不可重复追加。
### Details
分支 B 增量重算时由首版 build.py 精确替换生成新脚本，新增逐卡对照表误用 result["tier"] 导致 KeyError；另把首版 3 张专家卡又追加一次，ecard 35→38 与校验期望值冲突。还有 make 脚本变量未定义、old_string 多带一个引号导致 MISS。
### Suggested Action
生成对照表前先打印 result.keys() 确认字段名；同日多版一律从 prev-supp.html 取专家卡切片、不跑 EXPERT_NEW；所有 rep() 带 assert 且先在原文件 grep 精确串。
### Metadata
- Source: error
- Related Files: .workbuddy/tmp/news1209b/make1209b.py
- Tags: morning-brief, scoring, slice-reuse
- Pattern-Key: docs.slice-reuse-field-mismatch
- Recurrence-Count: 1
---
