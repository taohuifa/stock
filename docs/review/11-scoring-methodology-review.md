# 11 · 看涨跌与置信度公式：更优算法评估（方法论复盘，非现行规范）

> 建立：2026-11-25 16:0x HKT（老大提问：「分析下网上资料，你的看涨跌、置信度公式是否有更优的算法？」）
> 定位：**评估与建议文档**，不是可执行规范。现行打分模型唯一事实源仍是 `docs/spec/10-signal-scoring.md` + `~/.workbuddy/skills/stock-decision-brief/scripts/config.json`。
> **状态更新 2026-11-25 19:4x：数据层再重构——老大指出「要记原输入，不是记算完的分数，具体值用算法跑一遍就有」。原输入（`raw/{run_id}.json` + `raw_inputs.csv`）成为唯一事实源，分数由 `replay.py` 随时重放；落地细节见 `10` §9。** 本文 §5 阶段 1「每期落库」据此修正为「落原输入」。
> **状态更新 2026-11-25 16:1x：老大已批准 A 路线并要求「每期评估数据落 CSV 便于训练」，本文 §2 的三处缺陷与 §5 的阶段 0/1/2 已实施。** 落地细节（新公式、折扣系数、校准冷启动、训练面板字段、影子模式纪律）一律以 `docs/10` §4/§5/§8/§9 为准；本文保留为「为什么这么改」的论证留痕，不再作为待办清单。B 路线（Purged Walk-Forward 学权重 + Conformal 弃权）与 C 路线仍按原判断：B 待样本与 point-in-time 面板，C 不做。
> 检索：2026-11-25 HKT。金融 MCP（腾讯自选股）为行情/资讯接口，不覆盖概率校准与模型验证的方法论文献，按 `workbuddy-finance-skill` 路由降级到跨源检索（domain_search，2 轮）；来源与分级见 §8。检索结果非实时行情，方法论文本需核实原文。
> 关联：`10`（现行模型）、`03`（证据分级与交付物唯一结论）、`06`（历史踩坑，尤其「分钟级信号不得改日级结论」「主观概率噪声带」）、`05`（老大关注点）。

---

## 0. 一句话结论

**有更优算法，但优先级最高的不是「换一个打分公式」，而是「先修三个不依赖任何新数据的结构性缺陷」。**

更优方向 = 把「启发式分数（heuristic score）」升级为「校准概率（calibrated probability）」，并把现在一个 0–100 的「置信度」拆成三个可以分别验证的量：**方向概率**、**模型校准质量**、**单期数据可得性**。在「8 只固定标的 / 每期 8 张卡 / 人工盘前扫读」的约束下，推荐 **事后概率校准（Platt / Isotonic）+ Brier/ECE 诊断 + 平滑折扣**；**不建议**端到端机器学习或深度时序模型（样本量与可解释性都不支持）。

反向声音：调研明确提醒「永远输出基准率的模型校准完美但毫无用处」。次日方向本身接近弱可预测，最诚实的改进可能不是把置信度算得更花哨，而是**收紧或取消「高」档位**、承认方向判别的能力上限。

---

## 1. 现行公式（复述，便于对照）

来源：`docs/10` §4、`scripts/score.py` `combine()`、`scripts/config.json`。两者实现一致。

| 环节 | 公式 | 参数 |
|---|---|---|
| 合成分 | `S = Σ(wᵢ · sᵢ) / 2 ∈ [−1, +1]` | 港股权重 25/25/15/15/10/10；美股 25/20/15/15/10/15；sᵢ ∈ {−2…+2} |
| 方向闸 | `S ≥ +0.25` 看涨；`S ≤ −0.25` 看跌；否则震荡 | `dir_gate = 0.25` |
| 一致闸 | `A = 与 S 同向的非零因子权重和 / 全部非零因子权重和`；方向结论要求 `A ≥ 0.6` | 不满足降为震荡 |
| 方向强度 | `D = min(|S| / 0.6, 1)` | `full_strength_S = 0.6` |
| 一致度 | `A' = max(0, (A − 0.5) / 0.5)` | — |
| 完整度 | `C = Σ(wᵢ · cᵢ)` | final=1 / 盘中或时滞=0.5 / 缺失=0 |
| **置信度** | `round(100 × (0.5·D + 0.3·A' + 0.2·C))` | `wD/wA/wC` |
| 震荡特例 | `D = 1 − |S|/0.25`；`A' = 1 − A'` | **反向定义** |
| 风险封顶 | `min(raw, cap)`，取最严者 | 完整度<0.7→65；涨跌±10%→70；震荡→70；振幅≥15%或10日±30%→70；重大事件→60 |
| 档位 | ≥75 高 / 55–74 中 / 40–54 低 / <40 → 强制「震荡（信号不足）」 | — |
| 校准闭环 | 按档位累计命中率，≥20 张样本后若连续 2 周低于目标再调权重 | 高≥65% / 中≥55% / 低不考核 |

**关键事实：置信度公式里没有任何一项与「历史实际命中率」挂钩。** D 是信号极端程度，A′ 是模型内部自洽程度，C 是输入质量。三者加权得到的数，是**证据强度**，不是统计意义上的置信度。

---

## 2. 结构性诊断（按修复成本从低到高）

### D1 · 震荡置信度反向定义（逻辑缺陷，最该先修，零数据成本）

现行 `D = 1 − |S|/0.25`、`A' = 1 − A'` 意味着：**S 越接近 0（模型越没方向）、因子越不一致（内部越乱）→ 置信度越高**。这把「模型什么都没说清楚」编码成了「我很确信是震荡」。

正确区分：多空力量均衡是「震荡」的证据；**因子互不一致是「模型不确定」的证据，不是「震荡」的证据**。震荡的置信度应来自「预测分布集中在 flat 类」或「保形预测集合包含 flat」，而不是「其他方向证据弱」。

实例：当日 15:50 版 MINIMAX-W 由看跌转震荡、置信度 65，部分来自这一反向定义，而非来自任何「震荡更可预测」的证据。

### D2 · 伪独立加权（统计缺陷，零数据成本）

`S` 与 `A` 由**同一批因子分数**导出（A 是 S 同向因子的权重占比）。`0.5·D + 0.3·A'` 把同一信息重复计入两次，等于人为压低了置信度的方差、让它看起来比实际更稳定，也放大了方向闸与一致闸的耦合。这是历史踩坑「主观概率存在 3–4pct 噪声带、无法判断档位变化是否构成结论变化」的直接成因——模型里根本没有第二个独立信息源可用于显著性判断。

### D3 · 硬截断不连续（工程缺陷，零数据成本）

`min(raw, cap)` 是阶跃函数。结论从看跌切到震荡会触发 `cap 70`，完整度跨 0.7 会触发 `cap 65`，事件录入触发 `cap 60` —— 输入连续变化、置信度却跳变。当日汇丰 24→63、智谱 51→61 这类大幅漂移，部分是数据补齐，部分是 cap 组合切换，二者无法从交付物里分离。更平滑的形态是**乘性折扣** `conf = raw × f(C, regime, event)`，且把折扣因子写进卡片而非藏在脚本里。

### D4 · 权重与阈值未经样本外标定

25/25/15/15/10/10、`dir_gate 0.25`、`agree_gate 0.6`、`full_strength_S 0.6` 均为专家设定，无 IC/IR 检验、无分层回测、无 walk-forward。§5 的「按档位命中率」是**事后监控**，只调权重、不回头修正置信度数值语义；且每期仅 8 张卡、按档位分层后每档样本更少，达到 20 张的调参门槛需要多期，调参本身又缺少多次试验校正。

### D5 · 跨资产共用一套参数

港股 AI 双雄（日振幅常 >10%）、银行股（低波动、利率链驱动）、美股指数与个股，波动机制与可预测性差异极大，却共用同一组权重、同一震荡带（±0.5% / ±1.0%）、同一 cap。校准应至少按资产类别 / 波动状态分层。

### D6 · 缺少校准与区分度的双指标

调研共识：好模型要**同时**满足「校准好 + 区分度高 + 概率尖锐」。当前只统计命中率，无法区分两种完全不同的失败：① 校准好但没区分度（永远预测基准率）② 区分度好但过度自信。而过度自信在交易里最危险，因为它会导致按 Kelly 或固定比例过度下注。

---

## 3. 网上资料对标（关键结论，非逐条翻译）

### 3.1 校准 ≠ 区分度

- **校准**：预测 70% 的样本，长期应约 70% 发生；**区分度**：能否把上涨样本排在下跌样本前面（AUC / PR-AUC / IC / MCC）。
- 一个「永远输出上涨基准率」的模型校准完美但毫无用处；AUC=1.0 的模型也可能概率全错。概率预测的标准原则是「在良好校准下最大化锐度」（Gneiting 等）。
- 对方向分类，**简单命中率意义有限**：若区间内 55% 样本上涨，「永远预测上涨」就有 55% 准确率，必须结合基准率、赔率与成本评估。

### 3.2 诊断工具（成熟、可直接采用）

| 工具 | 作用 | 对本项目的意义 |
|---|---|---|
| Reliability diagram / calibration curve | 预测概率分箱 vs 实际频率，完美＝对角线；点在下方＝过度自信 | 直接回答「65 分的卡实际命中多少」 |
| ECE / MCE | 平均 / 最差箱的校准误差；MCE 对高置信尾部敏感 | 高置信区正是仓位最大、最容易出事的区域 |
| Brier score | 严格正常评分规则，可分解为可靠性 + 分辨力 + 不确定性；均衡二分类下永远猜 0.5 得 0.25 | 把「准不准」变成可与 baseline 比较的单一数 |
| CORP / 分位数分箱 + bootstrap 置信带 | 解决等宽分箱中间挤满、尾部空箱；金融有效独立观测少，曲线噪声大 | 给「3–4pct 漂移」一个统计显著性判据 |
| MCC / PR-AUC / 混淆矩阵 + 类别占比 | 类别不平衡下比 accuracy 稳健 | 震荡类占比高时，准确率会虚高 |

QFRS（量化金融预测报告标准）要求分类任务至少报告 MCC、PR-AUC、ROC-AUC、平衡准确率、完整混淆矩阵与类别占比，外加 Brier 与 ECE；概率/区间任务用 CRPS/WIS、pinball loss 与经验覆盖率。

### 3.3 事后校准方法（不重训模型，最贴合本项目）

| 方法 | 形态 | 样本要求 | 适用 |
|---|---|---|---|
| **Platt scaling** | 一维逻辑回归 `σ(a·f+b)`，2 参数 | 小样本首选（<1000） | S 形失校准；**当前数据量最合适** |
| **Isotonic regression** | PAVA 非递减分段常数，无分布假设、保序、可审计 | 经验 >1000，甚至 1000–5000 | 树模型/金融数据常见非 S 形失校准；样本攒够后升级 |
| Beta / Dirichlet calibration | 三参数 / 多分类推广，可表示恒等映射 | 中等 | 多分类「涨/平/跌」整体概率向量校准 |
| Temperature / Matrix scaling | 单参数软化 logits，不改 argmax、不改 AUC | 小 | 神经网络场景，本项目暂用不上 |

铁律：**校准映射必须在模型没见过的留出集或折外预测上拟合，绝不能用训练集本身**；市场漂移时按滚动窗口（如最近 252 个交易日）重校准。

### 3.4 置信度的另一种形态：保形预测与弃权

- **Conformal prediction** 在可交换性假设下给出**有限样本覆盖保证**，不要求分布或模型设定正确。分类可输出预测集合：单元素 `{涨}` 视为高置信；多元素 `{涨, 跌}` 表示模糊 → 减仓或观望。
- 变体：**Split Conformal**（时序切分）、**CQR**（分位数回归 + 保形校正，高波动区间更宽）、**ACI**（漂移时动态调整目标水平）、**Mondrian**（按类别或波动状态分别校准，实现条件覆盖）。
- **选择性预测 / 弃权**：最大概率低于阈值或集合含多类时输出「观望」，以覆盖率换准确率。这可以**天然替代**现行「两道闸 + <40 强制震荡」的人造规则，且带统计保证。

### 3.5 时序验证（决定「权重能不能学」）

- 金融时序不满足 i.i.d.：随机 K 折会让模型用未来预测过去，指标系统性高估；**必须用 walk-forward / 滚动窗口**。
- 标签重叠（h 日前瞻收益）会让相邻样本共享未来路径、有效独立观测远少于行数 → 需 **purge（剔除标签窗口与测试期重叠的训练样本）+ embargo（测试块后丢弃一段）**；调参密集时用**嵌套时间序列 CV**；最终稳健性用 **CPCV + PBO + DSR** 校正多次试验。
- 特征值必须在预测时点严格可得；所有变换（标准化、PCA、缺失填充、截尾）只在训练折拟合；基本面按真实公布日滞后；用 point-in-time 成分股避免幸存者偏差；信号收盘后生成则必须按下一开盘价成交并计入成本。
- 本项目落地含义：**当前 `snapshot.json` 只存当期读数，没有历史因子面板**，任何「学权重」的方案都要先补这一步。

---

## 4. 候选路线对比

| | A · 事后校准（推荐立即做） | B · 折外学习权重（中期） | C · 端到端 / 在线贝叶斯（不建议） |
|---|---|---|---|
| 核心改动 | 保留六因子与结论形态，把 `S` 经 Platt/Isotonic 映射为 `P(涨/平/跌)`；置信度改由校准概率锐度 × 校准质量给出 | 建历史因子面板 → Purged Walk-Forward + 逻辑回归/有序分类/stacking 学权重；Conformal 输出预测集合与弃权 | Regime-switching 状态空间、深度时序 + ACI、在线贝叶斯更新 |
| 数据要求 | 现有逐期卡 + 次日实况，几十期即可起步 | 需 point-in-time 因子面板，≥3–5 年含完整市场周期 | 大量高频数据 |
| 改动量 | 小：新增校准层 + 诊断附录，`score.py` 主逻辑不动 | 中：新增落库、标签、回测、折外预测管线 | 大：重做数据与模型 |
| 可解释性 | **保住**六因子判断标准表（老大明确要） | 部分保留，权重变成学习值 | 基本丢失 |
| 能解决 | D1/D2/D3/D6、噪声带显著性、置信度的统计含义 | 再加 D4/D5、弃权规则 | 再加机制漂移 |
| 主要风险 | 样本少 → 校准曲线不稳、需 bootstrap 带；校准好不代表有区分度 | 8 只标的样本量偏少、易过拟合；实现复杂 | 样本量根本不够；晨报是人工扫读，ROI 低 |

**取舍结论**：A 是「语义修正」，B 是「建模升级」，C 是「换范式」。在现有约束下 **A 的边际收益最高、风险最低**；B 值得启动前置条件（历史因子落库），但不应在 A 的校准质量尚未度量之前就上；C 明确不做。

---

## 5. 推荐落地路线（条件化，未经老大批准不实施）

**阶段 0 · 零数据成本，先修缺陷**
1. 修 D1：震荡置信度不再用 `1 − A'`；改为「flat 类概率集中度」或至少让一致度保持正向（一致才可信）。
2. 修 D2：把 A′ 从置信度主项里拿掉或降权，改作独立披露的「因子自洽度」，避免与 D 重复计权。
3. 修 D3：`min(raw, cap)` 改为乘性折扣，折扣因子在卡片显式写出，让每次跳变可溯源。

**阶段 1 · 建立可验证性（不改动结论数字）**
4. 每期把「结论 / 置信度 / S / 次日实况」落库（现在校准表只在补充说明里，机器不可读）。
5. 补充说明新增诊断区：Brier（对比基准率 baseline）、ECE/MCE、可靠性图 + bootstrap 置信带、混淆矩阵与类别占比、MCC/PR-AUC。
6. 明确「置信度」的定义声明：现行值＝证据强度，不是命中概率；在校准样本达标前不得用于仓位。

**阶段 2 · 校准层（样本达标后启用）**
7. 用折外预测拟合 Platt（小样本）→ 样本 >1000 后换 Isotonic；输出 `P(涨/平/跌)`。
8. 置信度改为 `f(校准概率锐度, 全局校准质量 ECE, 数据可得性折扣)` 三者乘积或显式分层展示，而不是揉成一个数。
9. 每期滚动重估 ECE/Brier；覆盖率偏离名义水平或 ECE 突升即触发重校准。

**阶段 3 · 条件启动 B**
10. 前置条件：历史 point-in-time 因子面板 + 覆盖完整牛熊/高低波动的样本。未满足前不学权重。
11. 引入 Conformal 预测集合，把「弃权/观望」从规则变成带覆盖保证的统计量。

**验收指标**：校准前后 Brier / ECE 下降且 AUC / MCC 不退化；可靠性图落在 bootstrap 置信带内；分资产类别、分波动状态分别报告；任何改动先在影子模式并行跑 ≥20 期，不直接替换现行结论。

---

## 6. 三层论证（为什么值得改 / 为什么是 A / 为什么不走捷径）

**① 不改的后果**
- 功能层：置信度无法用于仓位或风控（Kelly 需要真实概率），只能当装饰性数字；「61 和 65 有没有区别」永远只能靠人工拍。
- 统计层：无法回答「这个模型到底准不准」，也分不清「没区分度」和「过度自信」；过度自信会让高置信档系统性高估。
- 可观测层：结论跳变（看跌→震荡）与数据补齐、cap 切换混在一起，事后无法归因；§5 校准只有命中率，不回头修正数值语义。

**② 为什么是 A 而不是 B/C**
- A 保持老大明确要的「看涨/看跌/震荡 + 六因子判断标准表」形态，只换底层数值语义，改动面最小。
- B 的前置条件（历史因子面板）当前不存在，硬上会变成「用几十期样本拟合六个权重」，正是调研警告的过拟合与数据窥探。
- C 在 8 只标的、人工扫读场景下收益递减，还会丢掉可解释性这一当前最值钱的资产。

**③ 为什么不走看起来更省事的捷径**
- 捷径 1「把置信度改名成信号强度，继续用启发式分数」：治标不治本，噪声带与档位跳变依旧无解，且等于放弃让置信度可用于决策。
- 捷径 2「直接上 LightGBM 端到端预测」：没有 point-in-time 面板、样本量不足、会丢判断标准表，还会引入前视偏差。
- 捷径 3「继续加专家规则补阈值」：每加一条规则多一个自由度，没有样本外验证与多次试验校正就是数据窥探（PBO/DSR 要防的正是这个）。

---

## 7. 边界与反直觉结论

- **校准不能替代经济显著性**：统计上更好的概率，若扣掉手续费/滑点后无利可图，仍无价值。任何评价最后都要映射到具体交易规则与成本后净值曲线。
- **次日方向接近弱可预测**：调研反复提醒基准率陷阱。因此最诚实的改进可能是**收紧「高」档位、扩大「观望/信号不足」区间**，而不是把置信度算得更精确。
- **本文是评估，不是变更**：`docs/10`、`config.json`、`score.py`、`render.py` 与所有 `reports/` 交付物均未改动。若老大批准实施，须按 `docs/README.md` 维护规则同步 `10` 头部更新日期、`06` 留痕，并在影子模式跑满观察期后再切换。
- **来源约束**：以下多为二手解释性网页与综述转载，学术原始文献（Platt 1999、Zadrozny & Elkan 2002、Guo 2017、Gneiting & Raftery 2007、López de Prado 的 purge/CPCV/PBO）应核实原文后再作为规范依据。检索日 2026-11-25 HKT，方法论文本非实时行情。

---

## 8. 参考来源（检索日 2026-11-25 HKT）

**一手 / 准一手（论文与标准，仍需核实原文）**
1. QFRS: quantitative finance reporting standards for forecasting, evaluation and trading claims（Brunel University 仓库全文，分类任务指标要求、成本后绩效）— https://bura.brunel.ac.uk/bitstream/2438/33856/3/FullText.pdf
2. Regime-Aware LightGBM for Stock Market Forecasting: A Validated Walk-Forward Framework（MDPI Electronics，100 折 walk-forward 内每折拟合 isotonic 校准、Brier/ECE）— https://www.mdpi.com/2079-9292/15/6/1334
3. Platt, J. (1999) Probabilistic outputs for SVMs；Zadrozny & Elkan (2002) KDD；Guo et al. (2017) ICML On calibration of modern neural networks —— 由下列综述转引，**需核实原文**

**非一手 / 媒体与博客（需核实原文，不与一手来源同等处理）**
4. Model Calibration（AI Solutions Wiki，Platt / Isotonic / Temperature 对比、各模型失校准倾向）— https://ai-solutions.wiki/glossary/model-calibration
5. Classifier calibration: a survey on how to assess and improve predicted class probabilities（Lacuna 转载综述，可靠性图 / ECE / Beta / Dirichlet / 多分类校准层级）— https://lacuna.tiptreesystems.com/work/classifier-calibration-a-survey-on-how-to-assess
6. 同上版本页（PyCalib、分箱问题、OOD 失效与认知不确定性）— https://lacuna.tiptreesystems.com/work/classifier-calibration-a-survey-on-how-to-assess/version/art_e727d8372914c2cc9e4bdbb3b512310c
7. Calibrate Models for Traders: Size Positions and Enforce Stand Aside（Discipline AI 博客，CORP 分箱、滚动重校准、Kelly/仓位与过度自信风险）— https://blog.disciplineaiapp.com/blog/model-calibration-trading
8. MQL5 Machine Learning Blueprint Part 12: Probability Calibration for Financial ML（bootstrap 置信带、PurgedKFold 折外 isotonic、ECE/MCE/Brier 三者分工）— https://www.mql5.com/en/articles/21938
9. Walk-forward / purged CV（OpenAlgo）— https://www.openalgo.in/quant/walkforward-purged-cv
10. Cross-validation in finance: purge 与 embargo（Wright Research）— https://www.wrightresearch.in/quant-glossary/cross-validation-in-finance
11. Backtesting ML trading strategies（Rebellion Research，嵌套 CV、CPCV、PBO/DSR）— https://www.rebellionresearch.com/backtesting-machine-learning-trading-strategies-a-rigorous-2026-guide
12. Data leakage / look-ahead bias in ML（research.mental-momentum.ai）— https://research.mental-momentum.ai/r/data-leakage-look-ahead-bias-machine-j69ghd
13. Feature engineering for financial ML（point-in-time 特征可得性）— https://dtsystems.dev/blog/feature-engineering-financial-machine-learning
14. Backtesting that does not lie to you（幸存者偏差、执行时延与成本）— https://precisionfederal.com/insights/backtesting-that-does-not-lie-to-you
15. 本地方法论对照：`workbuddy-finance-skill/references/quant-factor-research.md`（IC/IR、分层回测、前向偏差、walk-forward）、`references/systematic-strategies.md`（ML 策略避坑）

**检索路由说明**：金融 MCP（腾讯自选股）已连接但仅提供行情/财务/资讯数据，不覆盖概率校准与模型验证的方法论文献 → 按 `workbuddy-finance-skill` 检索路由表降级到第 2 层 domain_search，未使用 WebSearch 兜底。
