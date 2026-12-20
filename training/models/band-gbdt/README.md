# band-gbdt · 次日涨幅区间模型（GBDT 分位数，实验已否定）

结论：**不进生产**。13 折 walk-forward 下模型 pinball 劣于无参数 A2 基准，无一折显著更优。
完整论证见 `docs/review/17-ml-nextday-close-feasibility.md` §13。

## 文件

| 文件 | 作用 |
|---|---|
| `build_panel.py` | 建日频面板 `panel_daily.csv`（单元 = code × date，标签 y = 次日 change_pct） |
| `train_band.py` | 训练分位数 GBDT（P10/P90）+ walk-forward 评估；内含 V1/V2 两个变体 |
| `band_audit.py` | 带宽缩放方案对比（A1 60 日 / A2 120 日 / A3 全样本 / C EWMA / B HAR） |
| `band_fair.py` / `band_fair2.py` | 公平比较：统一标的集合与 t 区间，HAR 区间倍数改滚动估计去前视 |
| `ret_audit.py` | 次日收益率可预测性实测 |
| `diff_audit.py` | 定位 `change_pct` 与 `last` 反算偏差最大的日期（除权/拆股/数据错位） |
| `panel_daily.csv` | 面板产物，5291 行 × 26 列（21 特征 + y） |
| `train_band_out.txt` | 13 折评估输出留痕 |

## 协议（预先登记，不得事后调）

训练窗 500 日 / 测试窗 60 日 / 步长 60 日；purge 2、embargo 1；种子 [0,1,2]；
分位数 α = 0.10 / 0.90，名义覆盖 80%；scaler 只在训练折 fit；基准 A2 = 标的自身滚动 120 日 `change_pct` 经验分位。

## 实测结果

| 变体 | 覆盖率 | 宽度 | pinball | 相对 A2 |
|---|---|---|---|---|
| V1（原始标签 y） | 74.3% | 4.761 | 0.4719 | **1.070×（更差）** |
| V2（波动率缩放 y/absr_20） | 74.4% | 5.014 | 0.4613 | **1.046×（仍更差）** |
| A2 基准 | 77.9% | 5.395 | 0.4409 | — |

DM 检验：V1 第 1 折 p=0.0107、第 11 折 p=0.0001 显著**更差**，其余不显著；无一折模型显著更优。

## 输入与复现

- 输入：`../shared-inputs/kline/<code>_nofq.md`（westock CLI `kline --fq nofq` 的取数缓存）
- 复现：`python build_panel.py` → `python train_band.py > train_band_out.txt`
  （`train_band.py` 只 print，不写文件；`train_band_out.txt` 是 shell 重定向的产物）
- 依赖：`numpy` + `scikit-learn`（`HistGradientBoostingRegressor` / `StandardScaler`）
