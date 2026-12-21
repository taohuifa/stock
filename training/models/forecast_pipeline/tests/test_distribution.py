import os
import random
import sys
import unittest

_PKG = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(_PKG))

from forecast_pipeline.distribution import DistributionModel


def synth(n=300, seed=3):
    rnd = random.Random(seed)
    rows = []
    for _ in range(n):
        r1 = rnd.gauss(0, 1)
        rows.append({"r1": r1, "y": 2.0 * r1 + rnd.gauss(0, 0.1)})
    return rows


class DistributionTracerBullet(unittest.TestCase):
    def test_recovers_mean_and_keeps_quantiles_monotonic(self):
        rows = synth()
        model = DistributionModel(["r1"]).fit(rows[:200])

        for row in rows[200:260]:
            out = model.predict(row)
            self.assertLessEqual(out["p10"], out["p50"])
            self.assertLessEqual(out["p50"], out["p90"])
            self.assertAlmostEqual(out["mean"], 2.0 * row["r1"], delta=0.2)


if __name__ == "__main__":
    unittest.main()
