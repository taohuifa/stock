import os
import sys
import unittest

_PKG = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(_PKG))

from forecast_pipeline.anchor import range_anchor, valuation_anchor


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


class RangeAnchor(unittest.TestCase):
    def test_anchor_reports_range_position_and_source(self):
        bars = make_bars(300)
        price = bars[-1]["close"]
        a = range_anchor(bars, price=price, window=250)

        self.assertEqual(a["source"], "历史价格区间")
        self.assertEqual(a["price"], price)
        self.assertLessEqual(a["low"], price)
        self.assertLessEqual(price, a["high"])
        self.assertTrue(0.0 <= a["pct"] <= 1.0)

    def test_anchor_is_none_when_history_insufficient(self):
        self.assertIsNone(range_anchor(make_bars(50), price=100.0, window=250))


class ValuationAnchor(unittest.TestCase):
    def test_valuation_anchor_degrades_without_series(self):
        self.assertIsNone(valuation_anchor(None, price=100.0))
        self.assertIsNone(valuation_anchor([], price=100.0))


if __name__ == "__main__":
    unittest.main()
