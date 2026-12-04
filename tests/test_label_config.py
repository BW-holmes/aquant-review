import math
import tempfile
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

from course import config
from review import market, service, settings, signals


class LabelConfigTests(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        runtime = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        stack.enter_context(patch.object(settings, "RUNTIME", runtime))
        stack.enter_context(patch.object(market, "RUNTIME", runtime))
        stack.enter_context(patch.multiple(config, PREDICT_N_DAYS=5, LABEL_THRESH=0.02))
        signals.initialize()

    def test_signal_date_return_and_class_follow_the_same_rules(self):
        day = "2026-09-01"
        self.assertEqual(service.signal_view(day)["known_on"], "2026-09-08")
        with patch.object(config, "PREDICT_N_DAYS", 3):
            result = service.signal_view(day)
            self.assertEqual(result["known_on"], "2026-09-04")
            self.assertAlmostEqual(result["future_log_return"], math.log(11.64 / 11.67))
            self.assertEqual(result["actual"], "平")
            evaluation = service.assessment_result()
            self.assertEqual(evaluation["predict_n_days"], 3)
            self.assertIn("future_log_return", evaluation["rows"][0])
            self.assertNotIn("five_day_return", evaluation["rows"][0])
            with patch.object(config, "LABEL_THRESH", 0.001):
                self.assertEqual(service.signal_view(day)["actual"], "跌")
                snapshot = service.overview()
                self.assertEqual((snapshot["predict_n_days"], snapshot["label_thresh"]), (3, 0.001))

            self.assertEqual(service.signal_view("2026-11-05")["known_on"], "2026-11-10")
            pending = service.signal_view("2026-11-06")
            for field in ("known_on", "actual", "future_log_return"):
                self.assertIsNone(pending[field])
        self.assertEqual(service.signal_view(day)["known_on"], "2026-09-08")
        row = service.assessment_result()["rows"][0]
        self.assertEqual(row["five_day_return"], row["future_log_return"])

    def test_model_prompt_and_saved_signals_follow_horizon_and_threshold(self):
        day = "2026-09-01"
        bundled = service.signal(day, allow_generation=False)
        self.assertEqual(bundled["mode"], "replay")
        response = {"signal": "跌", "reason": "测试", "factors": ["rsi_14"]}
        with (
            patch.object(config, "PREDICT_N_DAYS", 3),
            patch("review.provider.generate_json", return_value=response) as generate,
        ):
            self.assertIsNone(service.signal_view(day)["record"])
            three_day = service.signal(day)
            self.assertEqual(three_day["mode"], "live")
            with patch.object(config, "LABEL_THRESH", 0.001):
                self.assertIsNone(service.signal_view(day)["record"])
                tighter = service.signal(day)
                self.assertEqual(tighter["mode"], "live")
                system = generate.call_args.args[0]
                self.assertRegex(system, r"(3|三)\s*个?交易日")
                self.assertIn("0.001", system)
                self.assertIn("-0.001", system)
                self.assertEqual(service.signal(day, allow_generation=False)["mode"], "replay")
                self.assertEqual(generate.call_count, 2)
            self.assertEqual(service.signal_view(day)["record"]["prompt_version"], three_day["prompt_version"])
        self.assertEqual(service.signal(day, allow_generation=False), bundled)
