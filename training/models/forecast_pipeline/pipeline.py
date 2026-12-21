# -*- coding: utf-8 -*-
"""端到端影子流水线：面板 → 切分 → 基准 → 训练 → 合成 → 台账。

只产出两行结论与审计层，不改任何现行结论链。
"""
from __future__ import annotations

from forecast_pipeline.anchor import range_anchor
from forecast_pipeline.baselines import dm_test, return_baselines
from forecast_pipeline.compose import compose
from forecast_pipeline.distribution import DistributionModel
from forecast_pipeline.ledger import Ledger
from forecast_pipeline.panel import build_panel, live_row
from forecast_pipeline.splitter import make_folds
from forecast_pipeline.volatility import HarVol

FEATURES = (
    "r1", "r2", "r3", "r4", "r5",
    "absr_5", "absr_10", "absr_20", "absr_60",
    "std_5", "std_20",
    "har_d", "har_w", "har_m",
    "ma_dev_5", "ma_dev_20", "ma_dev_60",
    "pos_20", "amp",
)


def _walk_forward_excess(rows, folds, horizon):
    """在测试折上比较模型与零基准，返回 (stat, p, n)。"""
    err_model, err_base = [], []
    for fold in folds:
        train = [rows[i] for i in fold.train_idx]
        test = [rows[i] for i in fold.test_idx]
        if len(train) < 10 or not test:
            continue
        model = DistributionModel(FEATURES).fit(train)
        for row in test:
            pred = model.predict(row)["mean"]
            err_model.append((row["y"] - pred) ** 2)
            err_base.append((row["y"] - 0.0) ** 2)
    if len(err_model) < 2:
        return None, None, len(err_model)
    stat, p = dm_test(err_model, err_base, horizon=horizon)
    return stat, p, len(err_model)


def run_shadow(bars, cfg, ledger_path=None, code="X", anchor=None):
    """跑一次影子预测，返回两行结论结构。"""
    horizon = cfg.get("horizon", 20)
    if anchor is None and cfg.get("anchor") == "range":
        anchor = range_anchor(bars, price=bars[-1]["close"],
                              window=cfg.get("anchor_window", 250))
    panel = build_panel(bars, horizon=horizon,
                        min_history=cfg.get("min_history", 60))
    rows = panel.rows
    folds = make_folds(rows,
                       train_days=cfg.get("train_days", 500),
                       test_days=cfg.get("test_days", 60),
                       step=cfg.get("step", 60),
                       purge=None,
                       embargo=cfg.get("embargo", 1),
                       horizon=horizon)

    stat, p_value, n_eval = _walk_forward_excess(rows, folds, horizon)
    significance = None if p_value is None else {"p_value": p_value,
                                                 "baseline": "zero",
                                                 "dm_stat": stat,
                                                 "n_eval": n_eval}

    # 当期预测：对准最新日线（特征齐全、标签未结），训练只用标签窗口已结束的样本
    target = live_row(bars, min_history=cfg.get("min_history", 60))
    if target is None:
        target = rows[-1]
    train = [r for r in rows if r["label_end_idx"] <= target["i"]]
    model = DistributionModel(FEATURES).fit(train)
    har = HarVol().fit(train)
    dist = model.predict(target)
    sigma = har.predict(target, horizon=horizon)

    price = target["close"]
    pred = {
        "horizon": horizon,
        "basis": "今日收盘",
        "mean": dist["mean"],
        "sigma": sigma,
        "p10": dist["p10"], "p50": dist["p50"], "p90": dist["p90"],
    }
    meta = {
        "n_samples": len(train),
        "min_samples": cfg.get("min_samples", 60),
        "cost": cfg.get("cost", 0.0),
        "data_completeness": cfg.get("data_completeness", 1.0),
        "invalidation": False,
        "event_in_window": False,
        "failure_level": price * (1.0 + dist["p10"] / 100.0),
        "failure_source": "P10",
    }

    out = compose(pred=pred, anchor=anchor, significance=significance,
                  threshold=cfg.get("threshold"), meta=meta)
    out["audit"]["panel_quality"] = panel.quality
    out["audit"]["as_of"] = target["date"]
    out["audit"]["n_folds"] = len(folds)

    if ledger_path:
        Ledger(ledger_path).append({
            "date": target["date"], "code": code, "horizon": horizon,
            "conclusion": out["action_line"]["conclusion"],
            "mean": out["action_line"]["mean"],
            "sigma": out["action_line"]["sigma"],
            "net_advantage": out["action_line"]["net_advantage"],
            "threshold": out["action_line"]["threshold"],
            "failure_level": out["action_line"]["failure_level"],
            "failure_source": out["action_line"]["failure_source"],
            "p10": dist["p10"], "p90": dist["p90"],
        })
    return out
