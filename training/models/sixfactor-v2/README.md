# sixfactor-v2 · 现行六因子打分模型

本目录只放**说明**；该模型的推理与拟合代码都在 skill 里，不在这里。

## 代码在哪

`~/.workbuddy/skills/stock-decision-brief/scripts/`（项目侧真身为 `.codebuddy/skills/stock-decision-brief/`）：

- `score.py` —— 六因子判据 → 合成分 S → 两道闸 → 置信度（推理）
- `config.json` —— 权重 / 阈值 / 闸门 / 置信度参数，**唯一可执行源**
- `calibration.py` —— 有序 logit 校准器拟合（**本模型唯一的"训练"代码**），由 `run.py` 每期调用
- `calibration.json` —— 校准器状态与产物，`score.py` 按 `HERE` 读取

`calibration.py` 留在 skill 是因为它属于每期流水线的一环，不是离线训练。

## 模型口径（以 `docs/spec/10-signal-scoring.md` 为准）

- 权重：港股/银行 25/25/15/15/10/10；美股 25/20/15/15/10/15；指数 F5=0、F6=25
- 两道闸：方向闸 `|S| ≥ 0.25`，一致闸 `A ≥ 0.6`（不过则降为震荡）
- 冷启动置信度 `round(100 × (0.7·D + 0.3·C) × quality × discount)`，**是证据强度、不是命中概率**
- 乘性折扣 0.95（完整度<0.7）/ 0.95（大幅波动）/ 0.90（重大事件）/ 0.96（震荡结论）
- 档位：≥75 高 / 55–74 中 / 40–54 低 / <40 强制震荡

## 训练状态

- 校准门槛：`min_samples=60` 且每类 ≥8
- 当前：`enabled=false`、`n_samples=40`（跌 18 / 震 10 / 涨 12）、`brier`/`ece` 为 null —— **从未拟合过**
- 独立样本 47，其中 7 条缺 `S`（10 期未重放，见 `replay.py --all`）

## 数据（都在 `training/` 根）

| 文件 | 性质 |
|---|---|
| `raw/{run_id}.json` | 原输入事实源（无损） |
| `raw_inputs.csv` | 原输入扁平表，424 行 × 98 列，不含打分结果 |
| `replayed_scores.csv` | 派生：当前算法重放的统一口径分数，344 行 |
| `scoring_log.csv` | 派生：每期打分明细，232 行 |

`model_version` 实测分布：`scoring_log.csv` 为 v1 24 行 / v2 208 行；`replayed_scores.csv` 全为 v2。
