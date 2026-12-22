# AGENTS.md — 工作区入口

> 本文件是接手本工作区的 Agent / 自动化任务的**唯一入口**。
> **只写流程和目录指引**：不含任何具体指标、代码、阈值、口径或数值；所有具体内容一律在 `docs/` 下，按索引读取。
> 开工前必须按 §2 顺序读完三份必读，不要凭记忆或直觉直接取数、落档、生成报告。

## 1. 目录指引

| 路径 | 用途 | 详细说明 |
|---|---|---|
| `AGENTS.md` | 本文件：流程与目录指引 | — |
| `docs/` | **全部**规范、经验、股票分析方法、用户习惯，按类别分层 | `docs/README.md`（索引与维护规则） |
| `docs/spec/` | **现行规范** 01–07 / 09 / 10；必读 05 → 10 → 03 都在此 | `docs/README.md` |
| `docs/review/` | 评估 / 复盘 11–18，**非现行规范**，不改模型阈值 | `docs/README.md` |
| `docs/reference/` | 专题索引 08（高股息选股技能包交付记录） | `docs/README.md` |
| `docs/learnings/` | 学习台账收件箱（`LEARNINGS.md`、`ERRORS.md`、`FEATURE_REQUESTS.md`）；**根目录不再有 `.learnings/`**，兼容链接已清理 | `docs/README.md` 维护规则 6 |
| `docs/CHANGELOG.md` | 逐期版本流水（从 `docs/README.md` 拆出） | `docs/README.md` |
| `docs/spec/09-background-known.md` | 背景知识已知库（名词解释豁免清单），含脚本唯一读取的 JSON | 生成「三、这些词是什么意思」栏目时按此过滤；详见 `docs/README.md` |
| `reports/` | 全部交付报告的唯一存放位置，**按内容分子目录** | `docs/spec/04-report-spec.md`；`reports/README.md` |
| `reports/daily/` | 每日财经晨报主报告 + 补充说明（相对路径互链，必须同目录）、早期收盘报 | `docs/spec/04-report-spec.md` §7/§10 |
| `reports/screening/` | A 股高股息选股研报 | `docs/reference/08-dividend-screening-skill.md` |
| `reports/research/` | 模型测试 / 量化训练 / 巡检评估报告 | — |
| `training/` | 训练数据与面板（原输入事实源 / 派生表 / 影子日志 / 无损快照）；`dim-viewer/` 为只读维度巡检工具 | `docs/spec/10-signal-scoring.md` §9；`training/dim-viewer/README.md` |
| `.codebuddy/skills/` | **双平台共享技能层**（WorkBuddy 与 CodeBuddy 都读项目级 `.codebuddy/`）；`stock-decision-brief` 为指向用户级 skill 的目录联接，单一事实源不复制 | 本文件 §2 |
| `.workbuddy/tmp/` | 每期取数脚本与原始数据（一次性，不进交付）；160 个 `news*` 目录中 **107 个原输入快照只此一份**，清理前必须出清单确认 | `.workbuddy/tmp/README.md`；`docs/spec/01-analysis-workflow.md` |
| `.workbuddy/memory/` | 项目长期记忆与当日日志 | `docs/README.md` |
| `.workbuddy/automations/` | 自动化历史执行流水 | `docs/README.md` |
| `.workbuddy/dist/` | 技能包分发产物（`quality-dividend-screening`） | `docs/reference/08-dividend-screening-skill.md` |

> `.workbuddy/` 是平台私有运行时：顶层只保留 `memory/` `automations/` `tmp/` `dist/` 四个约定目录，散落文件一律归入 `tmp/`；目录名不要改，WorkBuddy 按这些名字读写。

> 报告一律进 `reports/` 并按内容归 `daily/` / `screening/` / `research/`，不平铺在根；训练数据一律进 `training/`；工作区根目录的业务文件与目录只保留 `AGENTS.md`、`README.md`、`docs/`、`reports/`、`training/`、`.codebuddy/` 与 `.workbuddy/`。命名与存放细则见 `docs/spec/04-report-spec.md` 与 `reports/README.md`。

## 2. 开工入口（2026-11-24 起：先走 skill，再按需查 docs）

**执行手册**：user-level skill `stock-decision-brief`（`~/.workbuddy/skills/stock-decision-brief/SKILL.md`）——硬闸门、分支判定、时间预算、交付顺序都在那里。晨报 / 个股分析 / 涨跌预测 / 质疑复核一律先加载它。

**必读（只这三份）**：

| 顺序 | 文档 | 读什么 |
|---|---|---|
| ① | `docs/spec/05-user-focus.md` | **最高优先级**：用户习惯、固定关注点、自检红线 |
| ② | `docs/spec/10-signal-scoring.md` | **个股结论与置信度打分模型**（因子 / 权重 / 判据 / 置信度 / 卡片格式）。优先于 03/04/05/07 中的旧三档条款 |
| ③ | `docs/spec/03-conclusion-discipline.md` | 交付物唯一结论、前提校验、证据分级 |

**按需查**（遇到再读，不必每期通读）：

| 文档 | 什么时候查 |
|---|---|
| `docs/spec/01-analysis-workflow.md` | 流程细节、脚本分层、去重参数 |
| `docs/spec/02-data-channels.md` | 取数接口、代码表、口径冲突 |
| `docs/spec/04-report-spec.md` | 报告版式、全内联、校验清单（三档卡条款已由 `10` 替换） |
| `docs/spec/06-incident-lessons.md` | 遇异常先查 |
| `docs/spec/07-stock-analysis.md` | 分析维度、银行股六维、专家视角框架库 |
| `docs/spec/09-background-known.md` | 仅生成名词解释栏目时：读 §1 JSON 过滤已收录词 |

规范经验统一沉淀在 `docs/`，本文件不重复正文；新经验按 `docs/README.md` 的维护规则回写，避免多处漂移。

## 3. 标准流程

```
[加载 skill + 读三份必读]
  → [前置检查：交易日结构 / 分支判定（全新 / 增量重算 / 轻量复核 / 质疑复核）/ 凭证状态]
  → [★每次必拉最新行情与资金数据，禁止沿用上一轮读数★]
  → [取数：按任务要求的维度做文档召回 + 结构化行情 + 定向快讯]
  → [时间过滤与跨源去重]
  → [反向验证查询：防单边叙事]
  → [主题归类 + 逐条深度摘要]
  → [个股六因子打分 → 结论 + 置信度 + 判断标准表  ★按 docs/10，落档前按 docs/03 自检口径★]
  → [生成报告]
  → [★先交付★ → 结构校验（最多一轮修复）→ 记忆回写]
```

各阶段的具体动作、参数、通道与判定规则见 `docs/01`；个股分析的方法与框架见 `docs/07`；落档复查见 `docs/03`；报告校验见 `docs/04`。

**顺序纪律**：复查要发生在**给结论之前**，不是写完报告之后；生成后复核只用于验证漂移与结构性变化。

## 4. 通用工作原则

- 具体规范、指标、口径、阈值**一律以 `docs/` 为准**，本文件不承载细节；两者冲突时以 `docs/` 为准并回写本文件的指引。
- 结论一致性、证据权重、交付物与对话表述的关系，按 `docs/03` 执行。
- 数据缺口如实声明，不用其他来源凑数；引用注明时间与来源。
- 交付遵循 `docs/spec/04-report-spec.md`：晨报双文件放 `reports/daily/`，交付时展示文件，对话只给摘要与路径。

## 5. 交付与记忆

- 交付：展示 `reports/` 下的报告文件；对话里只给一句摘要 + 路径，不重复正文。
- 每期结束后：追加当日 `.workbuddy/memory/YYYY-MM-DD.md` 日志，向自动化 memory 写简短高层摘要（不写全文）。
- 长期约定写 `.workbuddy/memory/MEMORY.md`，并同步指针到本文件与 `docs/`。

## 6. 维护

- **单一事实源**：一条规范只写在一处；本文件只做索引与流程，正文放 `docs/`。
- 新经验按主题追加到对应文档并在文档头标注更新日期，同时写一条当日日志。
- 已修复的历史坑保留，标注状态，因为同类错误会换形态复发。
- 详细维护规则见 `docs/README.md`。
