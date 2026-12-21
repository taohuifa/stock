import os
import sys
import tempfile
import unittest

_PKG = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(_PKG))

from forecast_pipeline.ledger import Ledger
from forecast_pipeline.pipeline import run_shadow


def make_bars(n, step=0.5):
    bars, close = [], 100.0
    for i in range(n):
        prev = close
        close = round(close * (1 + step / 100.0), 6)
        bars.append({
            "date": "2021-%05d" % i,
            "close": close,
            "high": close * 1.01,
            "low": close * 0.99,
            "change_pct": (close / prev - 1) * 100,
            "turnover": 1.0,
        })
    return bars


class PipelineEndToEnd(unittest.TestCase):
    def test_shadow_run_produces_two_lines_and_one_ledger_row(self):
        bars = make_bars(500)
        cfg = {"horizon": 20, "min_history": 60, "train_days": 150,
               "test_days": 40, "step": 40, "embargo": 1,
               "threshold": None, "cost": 0.3, "min_samples": 60}

        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "shadow.csv")
            out = run_shadow(bars, cfg, ledger_path=path, code="X")

            self.assertEqual(out["time_window"], 20)
            self.assertIn(out["action_line"]["conclusion"], ("适合操作", "观望", "回避"))
            # 未接入估值数据 → 价格位置必须降级，不得冒充价值判断
            self.assertEqual(out["price_line"]["status"], "no_anchor")
            # 阈值未登记 → 只能是观望
            self.assertEqual(out["action_line"]["conclusion"], "观望")
            self.assertIn("阈值未登记", out["action_line"]["reason"])
            self.assertIn("significance", out["audit"])

            self.assertEqual(len(Ledger(path).rows()), 1)


class PipelineAnchor(unittest.TestCase):
    def test_range_anchor_fills_price_line(self):
        bars = make_bars(500)
        cfg = {"horizon": 20, "min_history": 60, "train_days": 150,
               "test_days": 40, "step": 40, "embargo": 1,
               "threshold": None, "cost": 0.3, "min_samples": 60,
               "anchor": "range", "anchor_window": 250}

        out = run_shadow(bars, cfg, ledger_path=None, code="X")

        self.assertEqual(out["price_line"]["status"], "ok")
        self.assertEqual(out["price_line"]["source"], "历史价格区间")
        self.assertTrue(0.0 <= out["price_line"]["pct"] <= 1.0)


class PipelineLivePrediction(unittest.TestCase):
    def test_prediction_targets_latest_bar_not_last_labelled_row(self):
        bars = make_bars(500)
        cfg = {"horizon": 20, "min_history": 60, "train_days": 150,
               "test_days": 40, "step": 40, "embargo": 1,
               "threshold": None, "cost": 0.3, "min_samples": 60}

        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "s.csv")
            out = run_shadow(bars, cfg, ledger_path=path, code="X")

            self.assertEqual(out["audit"]["as_of"], bars[-1]["date"])
            self.assertEqual(Ledger(path).rows()[0]["date"], bars[-1]["date"])


if __name__ == "__main__":
    unittest.main()
