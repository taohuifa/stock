import os
import sys
import unittest

_PKG = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(_PKG))

from forecast_pipeline.baselines import direction_baselines, return_baselines
from forecast_pipeline.panel import build_panel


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


def by_date(rows, preds):
    return {r["date"]: p for r, p in zip(rows, preds)}


class BaselineTracerBullet(unittest.TestCase):
    def test_all_baselines_present_and_causal(self):
        a = make_bars(300)
        b = make_bars(300)
        for bar in b[200:]:
            bar["close"] = bar["close"] * 1.4
            bar["high"] = bar["close"] * 1.01
            bar["low"] = bar["close"] * 0.99
            bar["change_pct"] = bar["change_pct"] * 2.0

        pa = build_panel(a, horizon=10, min_history=60)
        pb = build_panel(b, horizon=10, min_history=60)

        ra = return_baselines(pa.rows)
        da = direction_baselines(pa.rows)
        self.assertEqual(set(ra), {"zero", "hist_mean"})
        self.assertEqual(set(da), {"always_up", "always_down", "momentum"})

        cutoff = b[200]["date"]
        common = [r["date"] for r in pa.rows
                  if r["date"] < cutoff and r["date"] in {x["date"] for x in pb.rows}]
        self.assertTrue(common)

        for name, preds in list(ra.items()) + list(da.items()):
            ma = by_date(pa.rows, preds)
            mb = by_date(pb.rows, (return_baselines(pb.rows) if name in ra
                                   else direction_baselines(pb.rows))[name])
            for d in common:
                self.assertEqual(ma[d], mb[d], msg="%s@%s" % (name, d))


class BaselineDiscipline(unittest.TestCase):
    def test_ex_post_baseline_is_rejected(self):
        from forecast_pipeline.baselines import ex_post_majority

        panel = build_panel(make_bars(200), horizon=10, min_history=60)
        with self.assertRaises(ValueError) as ctx:
            ex_post_majority(panel.rows)
        self.assertIn("事后", str(ctx.exception))


class SignificanceDM(unittest.TestCase):
    def test_dm_flags_real_improvement_and_ignores_identical_forecasts(self):
        import random
        from forecast_pipeline.baselines import dm_test

        rnd = random.Random(7)
        y = [rnd.gauss(0, 1) for _ in range(400)]
        base = [0.0] * len(y)
        good = [0.9 * v for v in y]

        err_base = [(a - b) ** 2 for a, b in zip(y, base)]
        err_good = [(a - b) ** 2 for a, b in zip(y, good)]

        stat, p = dm_test(err_good, err_base, horizon=1)
        self.assertGreater(stat, 0.0)      # 正值 = 模型损失更低
        self.assertLess(p, 0.01)

        stat0, p0 = dm_test(err_base, err_base, horizon=1)
        self.assertAlmostEqual(p0, 1.0, places=6)


class SignificanceMultiple(unittest.TestCase):
    def test_holm_adjustment_and_mcnemar_exact(self):
        from forecast_pipeline.baselines import holm_bonferroni, mcnemar_exact

        raw = [0.01, 0.04, 0.03]
        adj = holm_bonferroni(raw)
        self.assertEqual(len(adj), 3)
        for r, a in zip(raw, adj):
            self.assertGreaterEqual(a, r)
            self.assertLessEqual(a, 1.0)
        order = sorted(range(3), key=lambda k: raw[k])
        seq = [adj[k] for k in order]
        self.assertEqual(seq, sorted(seq))          # 按原始 p 排序后调整值单调不减

        # 与 docs/review/16 §3.1 的配对检验口径交叉校验：13 vs 15 → 双侧 p ≈ 0.8506
        self.assertAlmostEqual(mcnemar_exact(13, 15), 0.8506, places=4)
        self.assertAlmostEqual(mcnemar_exact(0, 0), 1.0, places=9)


if __name__ == "__main__":
    unittest.main()
