import os
import sys
import unittest

_PKG = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(_PKG))

from forecast_pipeline.panel import build_panel
from forecast_pipeline.volatility import HarVol, sigma_rolling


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


def sample_std(xs):
    m = sum(xs) / float(len(xs))
    return (sum((x - m) ** 2 for x in xs) / float(len(xs) - 1)) ** 0.5


class RollingSigma(unittest.TestCase):
    def test_sigma_uses_only_realized_labels_and_is_causal(self):
        a = make_bars(400)
        b = make_bars(400)
        for bar in b[300:]:
            bar["close"] = bar["close"] * 1.3
            bar["high"] = bar["close"] * 1.01
            bar["low"] = bar["close"] * 0.99
            bar["change_pct"] = bar["change_pct"] * 2.0

        pa = build_panel(a, horizon=20, min_history=60)
        pb = build_panel(b, horizon=20, min_history=60)
        sa = sigma_rolling(pa.rows, window=100)
        sb = sigma_rolling(pb.rows, window=100)

        self.assertEqual(len(sa), len(pa.rows))
        self.assertIsNone(sa[0])                       # 尚无已实现标签

        k = 150
        realized = [r["y"] for r in pa.rows[:k]
                    if r["label_end_idx"] <= pa.rows[k]["i"]]
        self.assertAlmostEqual(sa[k], sample_std(realized[-100:]), places=9)

        cutoff = b[300]["date"]
        for row_a, val_a, row_b, val_b in zip(pa.rows, sa, pb.rows, sb):
            if row_a["date"] < cutoff and row_a["date"] == row_b["date"]:
                self.assertEqual(val_a, val_b, msg=row_a["date"])


class HarSigma(unittest.TestCase):
    def test_har_sigma_positive_and_scales_with_sqrt_horizon(self):
        panel = build_panel(make_bars(400), horizon=20, min_history=60)
        har = HarVol().fit(panel.rows[:200])

        s20 = har.predict(panel.rows[250], horizon=20)
        s40 = har.predict(panel.rows[250], horizon=40)
        self.assertGreater(s20, 0.0)
        self.assertAlmostEqual(s40 / s20, (40.0 / 20.0) ** 0.5, places=6)


if __name__ == "__main__":
    unittest.main()
