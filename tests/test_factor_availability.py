import secrets
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd
from fastapi.testclient import TestClient

from review import auth, market, settings
from review.api import app


class FactorAvailabilityTests(unittest.TestCase):
    def test_prediction_and_pages_identify_the_missing_turnover_field(self):
        bars = pd.read_parquet(settings.DATA / "000001.parquet")
        day = "2026-09-01"
        bars.loc[pd.to_datetime(bars.trade_date).eq(day), "turnover"] = np.nan
        with tempfile.TemporaryDirectory() as tmp:
            runtime = Path(tmp)
            bars.to_parquet(runtime / "market.parquet", index=False)
            with (
                patch.object(market, "RUNTIME", runtime),
                patch.object(settings, "RUNTIME", runtime),
                TestClient(app) as client,
                patch("review.provider.generate_json") as model,
            ):
                password = secrets.token_urlsafe(24)
                auth.create_first_admin("tester", password, password)
                token = client.post("/auth/login", json={"username": "tester", "password": password}).json()["access_token"]
                client.headers.update({"Authorization": "Bearer " + token})
                factors = client.get("/factors", params={"day": day}).json()
                self.assertEqual(sum(value is not None for value in factors["values"].values()), 18)
                error = client.post("/signal", json={"day": day, "live": True})
                self.assertEqual(error.status_code, 422)
                message = error.json()["detail"]
                self.assertIn("行情源字段", message)
                self.assertIn("turnover", message)
                self.assertNotIn("预热", message)
                self.assertEqual(factors["factor_issue"], message)
                self.assertEqual(client.get("/signal", params={"day": day}).json()["factor_issue"], message)
                model.assert_not_called()

    def test_warmup_and_undefined_indicator_are_reported_separately(self):
        bars = pd.read_parquet(settings.DATA / "000001.parquet")
        bars[["open", "high", "low", "close"]] = 10.0
        bars.loc[bars.index[0], "turnover"] = np.nan
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "market.parquet"
            bars.to_parquet(path, index=False)
            with patch.object(market, "RUNTIME", Path(tmp)):
                _, frame = market.snapshot()
        first = market.factor_issue(frame.iloc[0], trading_days=1)
        self.assertIn("历史数据不足", first)
        self.assertIn("macd_hist", first)
        self.assertIn("行情源字段", first)
        self.assertIn("turnover", first)
        self.assertIn("历史数据不足", market.factor_issue(frame.iloc[32], trading_days=33))
        mature = market.factor_issue(frame.iloc[33], trading_days=34)
        self.assertIn("boll_pos", mature)
        self.assertIn("未能算出有限数值", mature)
        self.assertNotIn("预热", mature)
        self.assertNotIn("行情源字段", mature)

    def test_required_column_missing_from_snapshot_has_a_readable_error(self):
        bars = pd.read_parquet(settings.DATA / "000001.parquet").drop(columns="turnover")
        with self.assertRaisesRegex(ValueError, "行情快照缺少必需字段.*turnover"):
            market.normalize_bars(bars)
