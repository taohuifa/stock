import os
import sys
import tempfile
import unittest

_PKG = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(_PKG))

from forecast_pipeline.ledger import Ledger


def record(date="2026-12-21", code="X", horizon=20, conclusion="观望"):
    return {
        "date": date, "code": code, "horizon": horizon,
        "conclusion": conclusion, "mean": 1.1, "sigma": 5.4,
        "net_advantage": 0.148, "threshold": 0.5,
        "failure_level": 93.8, "failure_source": "P10",
        "p10": -6.2, "p90": 7.9,
    }


class LedgerTracerBullet(unittest.TestCase):
    def test_append_is_idempotent_per_key(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "shadow.csv")
            ledger = Ledger(path)

            self.assertTrue(ledger.append(record()))
            self.assertFalse(ledger.append(record()))          # 同键重复
            self.assertTrue(ledger.append(record(code="Y")))

            rows = ledger.rows()
            self.assertEqual(len(rows), 2)
            self.assertEqual({r["code"] for r in rows}, {"X", "Y"})

            # 重新打开同一文件仍幂等
            again = Ledger(path)
            self.assertFalse(again.append(record()))
            self.assertEqual(len(again.rows()), 2)


class LedgerBackfillGuard(unittest.TestCase):
    def test_backfill_writes_only_derived_fields(self):
        with tempfile.TemporaryDirectory() as tmp:
            ledger = Ledger(os.path.join(tmp, "s.csv"))
            ledger.append(record())
            before = ledger.rows()[0]

            self.assertTrue(ledger.backfill(
                {"date": "2026-12-21", "code": "X", "horizon": 20},
                actual=1.2, covered=1, triggered=0))

            after = ledger.rows()[0]
            for k in ("conclusion", "mean", "sigma", "net_advantage",
                      "threshold", "failure_level", "failure_source", "p10", "p90"):
                self.assertEqual(before[k], after[k], msg=k)
            self.assertAlmostEqual(float(after["actual"]), 1.2, places=9)
            self.assertEqual(after["covered"], "1")

    def test_backfill_unknown_key_returns_false(self):
        with tempfile.TemporaryDirectory() as tmp:
            ledger = Ledger(os.path.join(tmp, "s.csv"))
            ledger.append(record())
            self.assertFalse(ledger.backfill(
                {"date": "2026-12-21", "code": "ZZZ", "horizon": 20},
                actual=1.0, covered=1, triggered=0))

    def test_backfill_rejects_altered_original_field(self):
        with tempfile.TemporaryDirectory() as tmp:
            ledger = Ledger(os.path.join(tmp, "s.csv"))
            ledger.append(record())
            with self.assertRaises(ValueError):
                ledger.backfill(
                    {"date": "2026-12-21", "code": "X", "horizon": 20,
                     "conclusion": "适合操作"},
                    actual=1.0, covered=1, triggered=0)


class LedgerDiagnostics(unittest.TestCase):
    def test_diagnostics_report_coverage_and_realized_advantage(self):
        with tempfile.TemporaryDirectory() as tmp:
            ledger = Ledger(os.path.join(tmp, "s.csv"))
            for code in ("A", "B", "C"):
                ledger.append(record(code=code))
            ledger.backfill({"date": "2026-12-21", "code": "A", "horizon": 20},
                            actual=2.0, covered=1, triggered=0)
            ledger.backfill({"date": "2026-12-21", "code": "B", "horizon": 20},
                            actual=-1.0, covered=0, triggered=1)

            d = ledger.diagnostics()
            self.assertEqual(d["n_total"], 3)
            self.assertEqual(d["n_backfilled"], 2)
            self.assertAlmostEqual(d["coverage"], 0.5, places=9)

            actuals = [2.0, -1.0]
            m = sum(actuals) / 2.0
            sd = (sum((x - m) ** 2 for x in actuals) / 1.0) ** 0.5
            self.assertAlmostEqual(d["realized_advantage"], m / sd, places=9)


if __name__ == "__main__":
    unittest.main()
