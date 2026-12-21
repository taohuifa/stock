import os
import sys
import unittest

_PKG = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(_PKG))

from forecast_pipeline.panel import build_panel
from forecast_pipeline.splitter import find_leakage, make_folds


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


class SplitterTracerBullet(unittest.TestCase):
    def test_train_labels_never_reach_into_test_window(self):
        panel = build_panel(make_bars(400), horizon=20, min_history=60)
        folds = make_folds(panel.rows, train_days=100, test_days=40, step=40,
                           purge=None, embargo=1, horizon=20)

        self.assertTrue(folds)
        self.assertEqual(find_leakage(folds, panel.rows), [])

        for fold in folds:
            max_label_end = max(panel.rows[i]["label_end_idx"] for i in fold.train_idx)
            min_test_start = min(panel.rows[i]["i"] for i in fold.test_idx)
            self.assertLess(max_label_end, min_test_start)


class SplitterProtocolGuard(unittest.TestCase):
    def test_purge_below_horizon_is_rejected(self):
        panel = build_panel(make_bars(400), horizon=20, min_history=60)
        with self.assertRaises(ValueError):
            make_folds(panel.rows, train_days=100, test_days=40, step=40,
                       purge=5, embargo=1, horizon=20)


class StandardizerDiscipline(unittest.TestCase):
    def test_statistics_come_only_from_training_rows(self):
        from forecast_pipeline.splitter import Standardizer

        unfitted = Standardizer(["r1"])
        with self.assertRaises(RuntimeError):
            unfitted.transform({"r1": 1.0})

        panel = build_panel(make_bars(400), horizon=20, min_history=60)
        fold = make_folds(panel.rows, train_days=100, test_days=40, step=40,
                          purge=None, embargo=1, horizon=20)[0]
        train = [panel.rows[i] for i in fold.train_idx]
        test = [panel.rows[i] for i in fold.test_idx]

        scaler = Standardizer(["r1"]).fit(train)
        expected_mean = sum(r["r1"] for r in train) / float(len(train))
        self.assertAlmostEqual(scaler.stats["r1"]["mean"], expected_mean, places=9)

        # 反复变换测试折不得改变统计量（测试折信息不得回灌）
        before = dict(scaler.stats["r1"])
        for row in test:
            scaler.transform(row)
        self.assertEqual(before, scaler.stats["r1"])

        z = scaler.transform(test[0])
        self.assertAlmostEqual(
            z["r1"],
            (test[0]["r1"] - scaler.stats["r1"]["mean"]) / scaler.stats["r1"]["std"],
            places=9)


if __name__ == "__main__":
    unittest.main()
