# 08 · 优质高股息选股技能包（交付记录与索引）

> **定位**：专题沉淀，**非每期必读**。方法论正文、阈值、踩坑与评分细节的**唯一事实源**在
> `~/.workbuddy/skills/quality-dividend-screening/`，本文件只做索引与交付记录，不复制阈值，避免两处漂移。

## 1. 交付物

| 项 | 路径 / 值 |
|---|---|
| 技能本体 | `C:\Users\yutazhuang\.workbuddy\skills\quality-dividend-screening\` |
| 分发包 | `J:\temp\stock\.workbuddy\dist\quality-dividend-screening.skill`（40,730 bytes，zip） |
| 版本 | 1.0.0，2026-11-16 |
| 上一轮实盘研报 | `reports/screening/2026-11-13-A股高股息长周期分红选股.html` |

## 2. 网上方法论调研结论（摘要，出处见 `references/screening-framework.md`）

- **股息率是一个问题，不是一个答案**：高股息率只说明「为什么这么高」需要解释，不构成买入理由；不要在股息率排行榜上从上往下买。
- **顺序是「去伪 → 提纯 → 配置」**：先排雷（分红不可持续、派息率异常、现金流不覆盖、周期顶点），再用质量与估值提纯，最后靠组合分散控回撤。
- **制度化样板**：中证红利指数用「过去三年连续现金分红 + 三年平均现金股息率 + 0<股利支付率<1 + 权重上限」排雷，可作为硬门槛设计参照。
- **海外定义**：Dividend Aristocrats（标普 500 且连续 ≥25 年**提高**股息）/ Kings（≥50 年）/ Champions（不限标普 500）——是「提高股息」而非「连续分红」，不可直接套到 A 股。
- **口径分歧**：估值历史分位因指数口径、回溯窗口、截止日不同而差异极大，只并列标疑、不折算；TTM 股息率含中期/特别分红与多期叠加，>8% 逐只回查、>9% 默认剔除异常。
- 调研通道按金融场景固定优先级：金融 MCP → `domain_search` → `WebSearch`；非一手来源标「需核实原文」，不与公司公告同等采信。

## 3. 本地经验沉淀（指针）

`references/pitfalls-and-lessons.md` 收录 L1–L16，来源为 2026-11-13 A 股高股息研报实盘：TTM 特别分红放大、连续分红年数须按「方案实施 + 现金>0 + `reportEndDate` 归年度」重算、低 PB ≠ 低估值分位、银行/建筑股 PE 5 年分位 86%–99.76% 反例、负经营现金流硬降级、金融股口径不可比、`data_risk` 限频、交付物唯一结论、全内联校验的 `@import` 字面量陷阱等。评分与交付规范见 `references/scoring-and-report.md`，取数口径见 `references/data-playbook.md`。

## 4. 技能包结构

| 文件 | 作用 |
|---|---|
| `SKILL.md` | 触发条件、决策树、六步工作流 S0–S6、四道硬门槛、红线、数据路由、资源索引 |
| `references/screening-framework.md` | 网上方法论、默认阈值、一手指数规则、海外定义、来源清单 |
| `references/pitfalls-and-lessons.md` | 高股息陷阱 + 本地实盘踩坑 L1–L16 |
| `references/data-playbook.md` | 取数通道、字段口径、连续分红重算算法、限频兜底 |
| `references/scoring-and-report.md` | 100 分评分模型、报告结构、校验清单、正式修正流程、免责声明 |
| `scripts/screen_dividend.py` | 候选池 JSON → 打分/排序/派生统计；`--template` / `--input` / `--selftest` |
| `scripts/check_report.py` | HTML 交付前结构校验（全内联、裸 `&`、标签配平、结论同源、旧版残留） |

## 5. 校验结果（2026-11-16）

| 校验 | 结果 |
|---|---|
| 官方 `quick_validate.py` | `Skill is valid!`（EXIT 0；补齐 PyYAML 6.0.3 后运行） |
| 语法严格编译（`-W error::SyntaxWarning`） | 两脚本通过，无转义告警 |
| `screen_dividend.py --selftest` | PASS（纯合成数据，不含真实标的） |
| `check_report.py` 复核 11/13 研报 | **17 PASS / 0 WARN / 0 FAIL**；结论先行前三名与排序表一致、统计卡与档位标签同源 |
| `package_skill.py` | 7 文件入包，无模板示例、无 `__pycache__` |

## 6. 维护

- 新经验按主题写进对应 reference 并升 `metadata.version`，**一条规范只写一处**；本文件只更新索引与交付记录。
- 网上阈值随利率环境与监管规则变化，引用必须保留「来源 + 日期」，不写成永恒真理。
