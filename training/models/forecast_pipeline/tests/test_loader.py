import os
import sys
import unittest

_PKG = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(_PKG))

from forecast_pipeline.loader import parse_kline_md

SAMPLE = """| date | open | last | high | low | volume | amount | exchange | chg |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 2026-12-10 | 100.0 | 101.0 | 102.0 | 99.0 | 1000 | 100000 | 0.20 | 1.00 |
| 2026-12-09 | 99.0 | 100.0 | 100.5 | 98.0 | 900 | 90000 | 0.18 | -0.50 |
"""


class LoaderTracerBullet(unittest.TestCase):
    def test_parses_rows_sorted_by_date(self):
        bars = parse_kline_md(SAMPLE)

        self.assertEqual(len(bars), 2)
        self.assertEqual([b["date"] for b in bars], ["2026-12-09", "2026-12-10"])
        last = bars[-1]
        self.assertEqual(last["close"], 101.0)
        self.assertEqual(last["high"], 102.0)
        self.assertEqual(last["low"], 99.0)
        self.assertAlmostEqual(last["change_pct"], 1.00, places=9)


if __name__ == "__main__":
    unittest.main()
