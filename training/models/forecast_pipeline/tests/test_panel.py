import os
import sys
import unittest

_PKG = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(_PKG))

from forecast_pipeline.panel import build_panel


def make_bars(n, step=0.5):
    """合成日线：收盘价按固定步长上行，change_pct 与收盘价比值严格一致。"""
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


class PanelTracerBullet(unittest.TestCase):
    def test_label_is_forward_compounded_return(self):
        bars = make_bars(100)
        panel = build_panel(bars, horizon=5, min_history=60)

        # 行数 = 总根数 - 特征所需历史 - 标签所需未来
        self.assertEqual(len(panel.rows), 100 - 60 - 5)

        first = panel.rows[0]
        expected = 1.0
        for k in range(1, 6):
            expected *= (1 + bars[60 + k]["change_pct"] / 100.0)
        expected = (expected - 1) * 100
        self.assertAlmostEqual(first["y"], expected, places=9)

    def test_quality_report_declares_coverage(self):
        panel = build_panel(make_bars(100), horizon=5, min_history=60)
        self.assertEqual(panel.quality["n_bars"], 100)
        self.assertEqual(panel.quality["dropped"], [])
        self.assertEqual(panel.quality["horizon"], 5)


class PanelConsistency(unittest.TestCase):
    def test_inconsistent_bar_is_dropped_and_never_in_label_window(self):
        bars = make_bars(100)
        bars[70]["change_pct"] = 3.0  # 与收盘价比值（+0.5%）不一致，模拟拆股/除净

        panel = build_panel(bars, horizon=5, min_history=60)

        self.assertEqual(len(panel.quality["dropped"]), 1)
        dropped = panel.quality["dropped"][0]
        self.assertEqual(dropped["date"], bars[70]["date"])
        self.assertIn("一致", dropped["reason"])

        for r in panel.rows:
            self.assertNotIn(dropped["date"], (r["date"], r["label_start"], r["label_end"]))
            self.assertEqual(r["label_end_idx"] - r["label_start_idx"] + 1, 5)

        # 标签必须由「存活日线」复合得到，不得混入被剔除那根的涨跌幅
        kept = [b for b in bars if b["date"] != dropped["date"]]
        j = next(k for k, b in enumerate(kept) if b["date"] == bars[69]["date"])
        expected = 1.0
        for k in range(1, 6):
            expected *= (1 + kept[j + k]["change_pct"] / 100.0)
        row = next(r for r in panel.rows if r["date"] == bars[69]["date"])
        self.assertAlmostEqual(row["y"], (expected - 1) * 100, places=9)


class PanelFeatures(unittest.TestCase):
    FEATURES = (
        "r1", "r2", "r3", "r4", "r5",
        "absr_5", "absr_10", "absr_20", "absr_60",
        "std_5", "std_20",
        "har_d", "har_w", "har_m",
        "ma_dev_5", "ma_dev_20", "ma_dev_60",
        "pos_20", "amp",
    )

    def test_features_have_no_look_ahead(self):
        a = make_bars(120)
        b = make_bars(120)
        for bar in b[80:]:
            bar["close"] = bar["close"] * 1.5
            bar["high"] = bar["close"] * 1.01
            bar["low"] = bar["close"] * 0.99
            bar["change_pct"] = bar["change_pct"] * 3.0

        pa = build_panel(a, horizon=5, min_history=60)
        pb = build_panel(b, horizon=5, min_history=60)
        ra = {r["date"]: r for r in pa.rows}
        rb = {r["date"]: r for r in pb.rows}

        cutoff = b[80]["date"]
        common = [d for d in ra if d in rb and d < cutoff]
        self.assertTrue(common)
        for d in common:
            for k in self.FEATURES:
                self.assertIn(k, ra[d])
                self.assertAlmostEqual(ra[d][k], rb[d][k], places=9, msg=k)


class PanelLiveRow(unittest.TestCase):
    def test_live_row_is_latest_bar_with_features_and_no_label(self):
        from forecast_pipeline.panel import live_row

        bars = make_bars(120)
        row = live_row(bars, min_history=60)

        self.assertEqual(row["date"], bars[-1]["date"])
        self.assertIsNone(row["y"])
        for k in PanelFeatures.FEATURES:
            self.assertIn(k, row)

    def test_live_row_is_none_when_history_insufficient(self):
        from forecast_pipeline.panel import live_row

        self.assertIsNone(live_row(make_bars(30), min_history=60))


if __name__ == "__main__":
    unittest.main()
