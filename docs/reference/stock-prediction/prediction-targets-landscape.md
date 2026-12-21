# 股票预测算法的「预测目标」全景参考（外部资料汇编）

> **定位：参考资料，非现行规范，不改任何模型 / 阈值 / 已交付结论。**
> 建立：2026-12-21（老大「分析下网上对股市预测的算法，一般是预测什么？股价？涨跌？还是合理股价？」→ 联网多源检索 + 与本项目既有调研交叉核对）
> **口径声明（必读）**：本文数字**全部来自联网检索所得的二手转述与聚合页，未逐篇复核原文**；来源含论文摘要页、机构研究页、个人博客与聚合站，已在 §6 标注类型。要写入交付报告或对外引用，**必须回原文核对数字、样本区间与协议**。本项目自身的实测数字一律在 `docs/review/16-hit-rate-audit.md`、`docs/review/17-ml-nextday-close-feasibility.md` §2/§9/§13。
> 与 `review/17` §1 的关系：`17` §1 是 2026-12-11 的同题检索（8 条来源，聚焦「次日收盘价模型可行性」）；本文是**按「预测目标」重新分类**的更宽汇编，数字与 `17` §1 一致处已标注，**不复制其正文**。

---

## 0. 一句话结论

网上把预测目标分成五类：**① 股价水平 / 点位、② 收益率（横截面排序为主）、③ 涨跌方向、④ 波动率 / 区间、⑤ 估值型合理股价（目标价）**。

- **最常被采用：② 收益率，且以横截面排序 / 相对收益为主** —— 学术（Gu–Kelly–Xiu 系列）、开源（Qlib 默认标签）、业界（私募 3–20 日收益排名、卖方指增看 RankIC）三方一致。
- **被证明最不可预测：① 股价水平**（随机游走不可超越，Meese–Rogoff 方法在股票上重复验证）。
- **③ 方向名义最热、真实净预测力最弱**：文献常见 0.55–0.60，但扣除市场上涨漂移后常归零。
- **④ 波动率 / 区间可预测且最稳**，主要用于风控与仓位，不是选股 alpha。
- **⑤ 合理股价 / 目标价是卖方估值产物**，系统性偏高、方向正确率约 54%，不是 ML 主战场。

---

## 1. 五类预测目标总表

| 目标 | 典型表述 | 常用算法 | 评估指标 | 公开效果上限（二手转述） |
|---|---|---|---|---|
| **① 股价水平 / 点位** | 「预测下一期收盘价」「预测价格序列」 | LSTM / GRU / CNN / Transformer（单变量序列回归）、ARIMA、树模型 | RMSE / MAE / MAPE / R² | **几乎不可超越随机游走**。Meese–Rogoff 方法用于股票：即使给模型真实未来股息 / 盈利，随机游走仍与任何估计模型持平（1–12 月期）；Moosa–Burns 指出波动越大随机游走 RMSE 越高、而模型 RMSE 升得更快，所以「比不过」不是谜题。多数综述明确：以 MSE / RMSE 评估的预测模型通常不能战胜随机游走 |
| **② 收益率**（最常采用） | 「下期收益 / 超额收益 / 多期累计收益 / 横截面排序」 | 弹性网、PCR / PLS、随机森林、GBDT（LightGBM / XGBoost）、MLP / NN、LSTM / GRU、Alpha158 / Alpha360 类量价因子 | 样本外 R²、IC / RankIC、ICIR、分层多空收益、Sharpe、信息比率 | **Gu–Kelly–Xiu 2020（RFS）**：约 3 万只美股、1957–2016、**月度**、900+ 预测变量，样本外 R² —— OLS 全变量为**负**（约 −3.46%），弹性网 ≈0.11%，PCR / PLS ≈0.26–0.27%，树 ≈0.33–0.34%，神经网络峰值 **≈0.40%**（三层 NN）；价值加权多空十档 Sharpe **1.35**、等权 **2.45**；标普 500 择时 Sharpe 0.77 vs 买入持有 0.51。开源复现（2000–2021，免费数据）：RF 0.54% / GBRT 0.48% / NN3 0.43%（零基准），VW Sharpe 0.68–0.94。A 股卖方：海通混频深度学习因子周均 IC 0.03–0.04、中证 500 增强年化超额 16–22%、中证 1000 约 25%；清华硕士论文 IC≈0.058、ICIR>0.6、集成年化超额≈26%。业界经验：**样本外 RankIC 0.02–0.05 属常态，0.10 极罕见、大概率过拟合**；预测横截面排序（rank-normalized target）比预测原始收益更稳 |
| **③ 涨跌方向**（名义最热） | 「上涨 / 下跌 / 震荡」「次日涨跌」「择时信号」 | LSTM / GRU、SVM、随机森林、XGBoost / LightGBM（二分类目标）、注意力网络、二元交叉熵 | 方向准确率 DA、F1、AUC、平衡准确率、二项检验 p、择时 Sharpe | 随机游走下长期命中率理论 **50%**；文献典型 DA **0.55–0.60**。实证常被漂移吃掉：巴西 B3 逻辑回归 **50.60%**（p=0.0079，40,169 条样本外，2014-07→2026-08，45 折）——「统计显著、经济无意义」；美股标普 **52.55%** 扣掉上涨漂移后**平衡准确率 49.94%**（47,805 条，2013-12→2026-08，51 折，「永远猜涨」本身 52.77%）；S&P 500 2010–2025 walk-forward 方向相关系数 RF 0.022 / GB 0.016 / XGBoost 0.006 / ARIMA 0.100 / LSTM −0.003 ≈ 0；卖方 LSTM 沪深 300 择时准确率约 52.14%、年化 14.71% |
| **④ 波动率 / 区间**（最可预测） | 「已实现波动率预测」「VIX 预测」「分位数收益区间 / 仓位控制」 | HAR-RV（日 / 周 / 月已实现方差）、GARCH / GJR-GARCH、Realized GARCH、LSTM / TFT / TimesNet、LightGBM `objective='quantile'`、分位数回归 | QLIKE、MSE、MZ-R²、区间覆盖率、DM 检验 | **可预测且最稳**。HAR-RV 标普 500 样本外 QLIKE **0.223** vs GARCH-t 0.296 / SV 0.291，Realized GARCH 0.222（用高频已实现方差约好 **25%**）；HARQ（对测量噪声降权）QLIKE 再低约 15%，分离跳跃（HAR-CJ）无收益；HAR 样本外 R²≈0.45；S&P 500 2010–2025 波动率预测相关 GB 0.432 / GARCH 0.326；2020–2025 VIX / RV 极端尾部 LSTM / TFT 相比基线最多 MSE **−18.6%**，平静期 LGBM / HAR 占优。**反例**：60 场跨资产对战 GARCH 胜 31 / HAR 胜 1 / 平 28 —— 代理变量与损失函数选择可让排名翻转 |
| **⑤ 估值型合理股价（目标价）** | 卖方 12 个月目标价、DCF / PE 相对估值、一致预期目标价 | 分析师主观模型（DCF、PE / PB、可比公司）、一致预期数据库；近年才有 ML 辅助基本面建模 | 目标价绝对误差（MAPE / MAE）、方向正确率、隐含回报 vs 实际回报、乐观偏差 | 新兴市场 / 台湾样本：系统性高估 **9.4%**、绝对误差 **24.8%**、**方向正确率仅 54%**、一年期 MAE 39.1%；意大利样本误差 4%–46.81%（strong buy 组最高）、误差与隐含回报正相关、存在策略性夸大；Green–Hand–Sikochi 2024：目标价隐含估值**只在「宣称低估」时有预测力，且只有 16–18 美分 / 美元**，仅领先 1–2 个季度，宣称高估时无预测力；发新股公司目标价平均高估 80% |

> 补充：A 股卖方另有一条常见路线 —— **量化指增做横截面收益 / 因子排序**（RankIC、ICIR、超额收益、信息比率），风险端用 BARRA 风险模型，而不是预测价格水平。

---

## 2. 三条容易被忽略的机制

1. **「股价 R² = 0.95 / 精度 98%」是伪证据。** 收盘价序列近乎非平稳，naive「明天 = 今天」的 R² 就 ≈ **0.99**，模型只要学会复制今天即可拿到 0.95。GitHub 的 AAPL 复现里 **naive RMSE 2.67 反而最好**，LSTM 7.03 / GRU 7.04 / Transformer 9.49 —— 深度模型在价格水平上系统性更差。（与 `review/17` §1.1 同源结论）
2. **方向的基准不是 50%，是「永远猜涨」。** 标普 500 长周期约 52.8% 的交易日在涨（`review/17` §1.4 记 SPY 日频 54.569%）。Hellström 的二项算例：250 个交易日里，纯随机算法打出 54% 命中的概率 **9.2%**，打出 52% 的概率 **24%** —— 52% 的「模型」统计上并不比随机强。
3. **指标与目标错配是常态。** 有综述统计 190 篇 ML 收益预测论文，**74% 只在「误差 / 准确率」层比较**，没走完「预测 → 组合 → 成本 → 净 Sharpe」链条，且 MSE 类误差指标与投资指标相关性很低甚至为负。另有 arXiv 论文给出**方向准确率与样本外 R² 的二次关系**：DA 只有 0.55–0.60 时，MSE 最优点预测的 R² 理论值本就「微不足道」，出现负 R² 属预期 —— 所以「RMSE 很差但方向略高于 50%」不矛盾。

### 实务提醒

- **R² 很小 ≠ 没有经济价值**：GKX 个股月度 R² 仅 0.40%，分层多空 Sharpe 仍可达 1.35；反过来，回测 Sharpe 1.0–1.5 扣掉成本、容量、拥挤衰减后，可部署 Sharpe 常只剩 0.3–0.5。
- **前视偏差能抹掉「ML 优势」**：有复现研究剔除前视偏差后，策略 Sharpe 从接近 1 降到 0.15、超额不再显著。
- **基线必须是「能赢的朴素基准」**：方向要和「永远猜涨」比，准确率要和「不变化」比。
- **时间与地区口径不可混用**：GKX 为 1957–2016 美股月度；开源复现 2000–2021；波动率基准 2020–2025；A 股卖方多为 2017–2023 / 2026 区间回测（多为回测模拟、非实盘）。A 股因散户占比、涨跌停与 T+1，方向类择时常报 52% 左右，与美股（平衡准确率 49.94%）不同，但两者都未显著超过「无模型漂移」基准。

---

## 3. 与本项目的对照（**只陈述事实，不构成改模型的建议**）

| 本项目对象 | 对应上表类别 | 现状与口径 |
|---|---|---|
| 现行唯一在册训练目标：`calibration.py` 有序 logit（标签 `actual_label` 三分类，输出 `P(跌/震/涨)`） | **③ 方向类** | `enabled=false`、`fitted_at=null`，**从未拟合**；门槛 `60 / 每类8`；按 2026-12-21 只读核算，各组 `hk` 20 / `us` 22 / `bank` 5 / `usidx` 0 条。属网上「最热但最难被证明有效」的一类 |
| 现行结论链：六因子 → 两道闸 → 看涨 / 看跌 / 震荡 + 置信度 | **③ 方向类**（规则模型，零参数拟合） | 准确率现行口径见 `review/16`（2026-12-11：40 条 / 50.0%）；2026-12-21 按同口径重算为 **25/47 = 53.2%**，Wilson CI [0.392, 0.667]，对恒定猜跌 McNemar p=0.4996。与网上方向类结果（50.6% 显著但无经济意义、52.55%→平衡 49.94%）同一量级 |
| `training/models/band-gbdt`（13 折 walk-forward 分位数 GBDT） | **④ 区间 / 波动率** | pinball 0.4719 / 0.4613 劣于无参数 A2 0.4409（1.070× / 1.046×），**实验已否定、不进生产**（`review/17` §13） |
| `training/models/band-a2`（120 日经验分位数影子区间） | **④ 区间 / 波动率** | 无参数、非训练；回溯覆盖率 **78.0%**（名义 80%），影子第 1/20 期，8 条日志实况未回填 |
| `spec/10` §1.2「结论对应价位（目标价）」 | **≠ ⑤ 估值型合理股价** | 由震荡带方向兑现价与日级技术位给出，**不由置信度折算幅度、不给点估计、不混用卖方目标价**；与卖方 12 个月目标价（误差 24.8%、方向正确率 54%）不是同一物 |
| ② 收益率 / 横截面排序 | **本项目目前没有对应物** | `training/raw_inputs.csv` 是每期 8 行截面（424 行 / 47 条独立样本），不是日频面板，不能直接做横截面排序训练；日频面板 `panel_daily.csv`（5291 行）属区间实验隔离面板 |

---

## 4. 什么情况下应该更新本文

- 出现新的**目标形态**（如条件区间 + 概率联合输出、概率预测市场隐含概率）进入主流；
- 出现针对**港股 / A 股**的严格 walk-forward 方向或排序基准（当前多为回测模拟）；
- 本项目训练目标发生变更（校准器启用、换目标周期、新增区间头）—— 届时应回写 `spec/10` 与 `review/17`，本文只更新对照表。

---

## 5. 与既有文档的关系

| 文档 | 关系 |
|---|---|
| `review/17-ml-nextday-close-feasibility.md` §1 / §3 / §9.7 | 同题检索（2026-12-11，8 条来源）与本项目实测；本文只做目标分类汇编，不改其结论 |
| `review/16-hit-rate-audit.md` | 准确率唯一现行口径；本文 §3 引用其数字，不重算 |
| `review/14-price-forecast-roadmap.md` §1 / §6 | 「先定义预测是什么」与可证伪门槛；本文的五分类与该路线图的形态划分一致 |
| `spec/10-signal-scoring.md` §1.2 / §4 / §9.6 | 现行「目标价」「置信度两态」「校准冷启动」的唯一事实源；本文不改其任何条款 |
| `review/15-momentum-dominance-review.md` / `review/18-news-industry-factor-proposal.md` | 因子层实证与提案，与本文目标层并列，不互相覆盖 |

---

## 6. 来源清单（**全部为检索所得，未逐篇复核原文**）

| # | 来源 | 类型 | 用途 |
|---|---|---|---|
| 1 | Gu, Kelly & Xiu (2020), *Empirical Asset Pricing via Machine Learning*, RFS — [Mirova 摘要](https://www.research-center.mirova.com/en/research-library/Empirical-Asset-Pricing-via-Machine-Learning) ｜ [ConvexPi 摘要](https://www.convexpi.ai/papers/7cf9f140-bc75-420d-9413-f52eba494c4c) | 论文摘要页（二手） | ② 收益率：月度 OOS R² 0.11%–0.40%、Sharpe 1.35 / 2.45 / 0.77 |
| 2 | [财富策略《机器学习进入投资决策》2026-10-15](https://www.tceluecapital.com/news/2026-10-15_09a944.html) | 机构研究页（二手） | GKX 数字转述、三因子基准 0.16%/月、S&P 自下而上 1.80% R² |
| 3 | [Zenodo《Beyond Complexity: ML Fails at Equity Return Prediction but Succeeds at Volatility Forecasting》](https://zenodo.org/doi/10.5281/zenodo.20658039) | 论文（S&P 500，2010–2025） | ③ 方向相关 0.006–0.022 ≈ 0；④ 波动率相关 GB 0.432 / GARCH 0.326 |
| 4 | [GitHub `madeiragab/market-direction`](https://github.com/madeiragab/market-direction/blob/main/README.md) | 开源仓库 README | B3 50.60%（p=0.0079）、美股 52.55%→平衡 49.94%、always-up 52.77%、无策略跑赢买入持有 |
| 5 | [arXiv 2602.07841《A Quadratic Link between Out-of-Sample R² and Directional Accuracy》](https://arxiv.org/html/2602.07841v2) | 论文 | DA 与 OOS R² 的二次关系；DA 0.55–0.60 时 R² 理论值微不足道 |
| 6 | [Hellström (1999)《Data Snooping in the Stock Market》](https://people.cs.umu.se/thomash/reports/kiev99a.pdf) | 论文 | 随机游走下 50% 命中；250 日随机算法 54% 概率 9.2%、52% 概率 24% |
| 7 | [Meseguer · Realized Volatility](https://javiermeseguer.me/projects/bayesian-rv) ｜ [HAR-RV Python](https://javiermeseguer.me/projects/rv/har_rv_python) | 个人技术页（含可复现代码） | ④ HAR-RV QLIKE 0.223 vs GARCH-t 0.296 / SV 0.291 / Realized GARCH 0.222；HARQ 再低约 15% |
| 8 | [Monash 研究门户《Why is it so difficult to outperform the random walk?（Meese–Rogoff 应用于股价）》](https://research.monash.edu/en/publications/why-is-it-so-difficult-to-outperform-the-random-walk-an-applicati) ｜ [Flood & Rose PDF](https://andrewkrose.net/assets/documents/Exchange%20Rates/Exchange%20Rate%20Determination/Forecasting%20International%20Financial%20Prices%20with%20Fundamentals%20How%20do%20Stocks%20and%20Exchange%20Rates%20Compare/MRRedo.pdf) ｜ [Moosa & Burns (T&F)](https://www.tandfonline.com/doi/abs/10.1080/00036846.2014.972545) | 论文 / 论文 | ① 股价水平打不过随机游走的机制 |
| 9 | [Lee, Hsieh & Miao (2024), IREF](https://ideas.repec.org/a/eee/reveco/v93y2024ipap947-969.html) ｜ [Green, Hand & Sikochi (2024), RAST](https://www.hbs.edu/ris/Publication%20Files/22-008_df3eda5e-9e94-473d-a6de-4989e5f2c68c.pdf) ｜ [密歇根大学记录](https://record.umich.edu/articles/study-wall-street-analysts-routinely-inflate-stock-prices/) | 论文 / 机构新闻 | ⑤ 目标价：高估 9.4%、绝对误差 24.8%、方向正确率 54%、16–18¢/$、IPO 公司高估 80% |
| 10 | [Qlib 文档](https://qlib.readthedocs.io/) ｜ [FinRL](https://github.com/yubing744/FinRL) ｜ [CSI800 Qlib GRU-Attention 研究](https://github.com/TorresYue/csi800-qlib-gru-attention-research/) | 开源框架 / 仓库 | ② 主流标签形态：横截面收益 / 未来 10 日截面超额、RankIC |
| 11 | [Arithmion《ML for Return Prediction》](https://arithmion.com/learn/en/ml-quant-trading/ml-for-return-prediction) | 实务聚合页（二手） | RankIC 0.02–0.05 常态、0.10 罕见；可部署 Sharpe 衰减到 0.3–0.5 |
| 12 | [新浪财经 2026-08-03（私募：预测 3–20 日收益排名）](https://finance.sina.com.cn/roll/2026-08-03/doc-inikzqsf4560361.shtml) ｜ [新浪财经 2024-09-27（东吴金工 LSTM 沪深 300 择时）](https://finance.sina.com.cn/roll/2024-09-27/doc-incqqiwe1763735.shtml) | 媒体转述（二手） | ② 业界目标形态；③ 52.14% / 年化 14.71% |
| 13 | [海通《选股因子系列 87：高频与日度量价数据混合的深度学习因子》PDF](https://asset.quant-wiki.com/pdf/%E6%B5%B7%E9%80%9A%E9%80%89%E8%82%A1%E5%9B%A0%E5%AD%90%E7%B3%BB%E5%88%97%E7%A0%94%E7%A9%B687%EF%BC%9A%E9%AB%98%E9%A2%91%E4%B8%8E%E6%97%A5%E5%BA%A6%E9%87%8F%E4%BB%B7%E6%95%B0%E6%8D%AE%E6%B7%B7%E5%90%88%E7%9A%84%E6%B7%B1%E5%BA%A6%E5%AD%A6%E4%B9%A0%E5%9B%A0%E5%AD%90.pdf) ｜ [国泰海通因子轮动](https://stock.finance.sina.com.cn/stock/go.php/vReport_Show/kind/11/rptid/840423738761/index.phtml) ｜ [中信建投 Barra 风险模型](https://asset.quant-wiki.com/pdf/%E4%B8%AD%E4%BF%A1%E5%9B%A0%E5%AD%90%E6%B7%B1%E5%BA%A6%E7%A0%94%E7%A9%B6%E7%B3%BB%E5%88%973%EF%BC%9ABarra%E9%A3%8E%E9%99%A9%E6%A8%A1%E5%9E%8B%E4%BB%8B%E7%BB%8D%E5%8F%8A%E4%B8%8E%E4%B8%AD%E4%BF%A1%E5%BB%BA%E6%8A%95%E9%80%89%E8%82%A1%E4%BD%93%E7%B3%BB%E7%9A%84%E6%AF%94%E8%BE%83.pdf) ｜ [清华学位论文](https://newetds.lib.tsinghua.edu.cn/qh/paper/summary?dbCode=ETDQH&sysId=303454) | 卖方研报 / 学位论文（二手） | ② A 股指增：周均 IC 0.03–0.04、超额 16–22% / 25%、RankIC 9–11%、IC≈0.058 |
| 14 | [ScienceDirect（VIX / RV 2020–2025 基准）](https://www.sciencedirect.com/science/article/pii/S0020025526014714) ｜ [Hedonist Intel（HAR-RV R²≈0.45）](https://intel.hedonist.trading/research/har-rv-realized-volatility-forecast) ｜ [VolPred 跨资产对战](https://volpred.com/reports/mile_e8d4f335) ｜ [VolPred K530](https://volpred.com/v3/reports/mile_daf56741) | 论文 / 聚合页（二手） | ④ 尾部 MSE −18.6%；HAR 样本外 R²≈0.45；GARCH 31 胜 / HAR 1 胜 / 28 平 |
| 15 | [Dessain 等（EAA 会议 slides）](https://www.eftconference.business-school.ed.ac.uk/sites/eft_conference/files/2022-06/Dessain%20slides.pdf) ｜ [ScienceDirect（190 篇 ML 收益预测综述）](https://sciencedirect.com/science/article/pii/S0957417422003967) ｜ [ResearchSquare 系统综述](https://www.researchsquare.com/article/rs-9471391/v1.pdf) | 综述（二手） | 74% 只在误差 / 准确率层比较；误差指标与投资指标相关性低或为负 |
| 16 | [The Quant 指南《如何评估 ML 交易论文》](https://thequant.space/guides/evaluate-ml-trading-paper) ｜ [Nvestiq](https://www.nvestiq.com/blog/can-ai-predict-the-stock-market) | 实务聚合页（二手） | 基线必须能赢的朴素基准；GKX 0.40% R² ≈ 52% 命中率 |
| 17 | [人民日报转载（前视偏差复现）](https://www.hubpd.com/hubpd/rss/uc/index.html?contentId=8358680908404426568) | 媒体转述（二手） | 剔除前视偏差后 Sharpe 从接近 1 降到 0.15 |
| 18 | [GitHub `davidalmeida90/machine-learning-trading-engine`](https://github.com/davidalmeida90/machine-learning-trading-engine/) | 开源仓库 | ② 开源复现 RF 0.54% / GBRT 0.48% / NN3 0.43%，VW Sharpe 0.68–0.94 |
| 19 | 项目内既有来源（2026-12-11）：`review/17` §1.8 的 8 条 | 项目文档 | 价格水平 R² 陷阱、AAPL naive RMSE 2.67 vs LSTM 7.03、SPY 恒涨 54.569%、Fischer & Krauss 2018、Krauss-Do-Huck 2017、行业实践区间（方向 55–65%→扣费 52–56%、波动率 regime 68–74%、幅度 <40%） |

> **引用纪律**：以上来源中，聚合页 / 博客 / 媒体转述只可用于"业界常见做法与量级"的定性判断；任何要写进交付报告的数字，必须回到原始论文或研报核对样本区间、费前费后口径与协议。
