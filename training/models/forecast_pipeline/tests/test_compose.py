import os
import sys
import unittest

_PKG = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(_PKG))

from forecast_pipeline.compose import compose

FORBIDDEN = ("position", "shares", "buy", "sell", "order", "仓位", "买入", "卖出")


def full_inputs():
    return {
        "pred": {"horizon": 20, "basis": "今日收盘", "mean": 3.0, "sigma": 4.0,
                 "p10": -6.2, "p50": 1.0, "p90": 7.9},
        "anchor": {"price": 100.0, "low": 92.0, "high": 118.0, "pct": 0.28,
                   "source": "PE 历史分位 + 波动带"},
        "significance": {"p_value": 0.01, "dm_stat": 2.5, "baseline": "zero"},
        "threshold": 0.5,
        "meta": {"n_samples": 300, "min_samples": 60, "cost": 0.3,
                 "data_completeness": 0.9, "invalidation": False,
                 "event_in_window": False},
    }


def assert_no_forbidden(testcase, node, path="root"):
    if isinstance(node, dict):
        for k, v in node.items():
            low = str(k).lower()
            for bad in FORBIDDEN:
                testcase.assertNotIn(bad, low, msg="%s.%s" % (path, k))
            assert_no_forbidden(testcase, v, "%s.%s" % (path, k))
    elif isinstance(node, (list, tuple)):
        for n, v in enumerate(node):
            assert_no_forbidden(testcase, v, "%s[%d]" % (path, n))
    elif isinstance(node, str):
        for bad in ("买入", "卖出"):
            testcase.assertNotIn(bad, node, msg=path)


class ComposeTracerBullet(unittest.TestCase):
    def test_actionable_when_net_advantage_clears_threshold(self):
        inp = full_inputs()
        out = compose(**inp)

        self.assertEqual(out["price_line"]["status"], "ok")
        self.assertAlmostEqual(out["price_line"]["pct"], 0.28)

        act = out["action_line"]
        self.assertEqual(act["conclusion"], "适合操作")
        self.assertAlmostEqual(act["net_advantage"], (3.0 - 0.3) / 4.0, places=9)
        self.assertAlmostEqual(act["failure_level"], 100.0 * (1 - 6.2 / 100.0), places=9)
        self.assertEqual(act["failure_source"], "P10")
        self.assertEqual(out["time_window"], 20)

        assert_no_forbidden(self, out)


class ComposeDegradation(unittest.TestCase):
    def test_missing_anchor_degrades_price_line_only(self):
        inp = full_inputs()
        inp["anchor"] = None
        inp["meta"]["failure_level"] = 93.8
        inp["meta"]["failure_source"] = "技术支撑"

        out = compose(**inp)
        self.assertEqual(out["price_line"]["status"], "no_anchor")
        self.assertIn("无估值锚", out["price_line"]["text"])
        self.assertIsNone(out["price_line"]["pct"])
        self.assertEqual(out["action_line"]["conclusion"], "适合操作")
        self.assertEqual(out["action_line"]["failure_source"], "技术支撑")
        assert_no_forbidden(self, out)

    def test_no_amplitude_forces_watch(self):
        inp = full_inputs()
        inp["pred"]["mean"] = None
        inp["pred"]["sigma"] = None

        out = compose(**inp)
        act = out["action_line"]
        self.assertEqual(act["conclusion"], "观望")
        self.assertIsNone(act["advantage"])
        self.assertIn("优势比不可算", act["reason"])
        assert_no_forbidden(self, out)

    def test_insignificant_excess_forces_watch(self):
        inp = full_inputs()
        inp["significance"] = {"p_value": 0.21, "baseline": "zero"}

        out = compose(**inp)
        self.assertEqual(out["action_line"]["conclusion"], "观望")
        self.assertIn("超额不显著", out["action_line"]["reason"])

    def test_missing_significance_forces_watch(self):
        inp = full_inputs()
        inp["significance"] = None

        out = compose(**inp)
        self.assertEqual(out["action_line"]["conclusion"], "观望")
        self.assertIn("无基准对照", out["action_line"]["reason"])

    def test_insufficient_samples_forces_watch(self):
        inp = full_inputs()
        inp["meta"]["n_samples"] = 20

        out = compose(**inp)
        self.assertEqual(out["action_line"]["conclusion"], "观望")
        self.assertIn("样本量不足", out["action_line"]["reason"])

    def test_unregistered_threshold_forces_watch(self):
        inp = full_inputs()
        inp["threshold"] = None

        out = compose(**inp)
        self.assertEqual(out["action_line"]["conclusion"], "观望")
        self.assertIn("阈值未登记", out["action_line"]["reason"])

    def test_invalidation_or_event_forces_avoid(self):
        for key in ("invalidation", "event_in_window"):
            inp = full_inputs()
            inp["meta"][key] = True
            out = compose(**inp)
            self.assertEqual(out["action_line"]["conclusion"], "回避", msg=key)

    def test_actionable_without_failure_level_raises(self):
        inp = full_inputs()
        inp["anchor"] = None          # 无价格可换算 P10
        inp["meta"].pop("failure_level", None)
        inp["meta"].pop("failure_source", None)

        with self.assertRaises(ValueError):
            compose(**inp)


    def test_model_worse_than_baseline_forces_watch(self):
        inp = full_inputs()
        # p 很小，但 DM 统计量为负 = 模型显著劣于基准
        inp["significance"] = {"p_value": 0.004, "dm_stat": -2.86, "baseline": "zero"}

        out = compose(**inp)
        self.assertEqual(out["action_line"]["conclusion"], "观望")
        self.assertIn("未优于基准", out["action_line"]["reason"])

    def test_missing_direction_forces_watch(self):
        inp = full_inputs()
        inp["significance"] = {"p_value": 0.01, "baseline": "zero"}   # 未给方向

        out = compose(**inp)
        self.assertEqual(out["action_line"]["conclusion"], "观望")
        self.assertIn("方向", out["action_line"]["reason"])


if __name__ == "__main__":
    unittest.main()
