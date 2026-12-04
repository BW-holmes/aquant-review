import json
import os
import secrets
import tempfile
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd
from fastapi.testclient import TestClient

from course import config
from course.eda_clean import deep_eda_clean
from course.feat_base import calc_base_factors
from review import auth, knowledge, market, research, settings, signals
from review.api import app
from review.provider import ModelError


class ReviewTests(unittest.TestCase):
    def setUp(self):
        fixtures = ExitStack()
        self.addCleanup(fixtures.close)
        runtime = Path(fixtures.enter_context(tempfile.TemporaryDirectory()))
        fixtures.enter_context(patch.object(settings, "RUNTIME", runtime))
        fixtures.enter_context(patch.object(market, "RUNTIME", runtime))
        # 以下历史样本的首次响应按五日、±0.02 生成。
        fixtures.enter_context(patch.multiple(config, PREDICT_N_DAYS=5, LABEL_THRESH=0.02))
        self.client = fixtures.enter_context(TestClient(app))
        password = secrets.token_urlsafe(24)
        auth.create_first_admin("test-owner", password, password)
        session = self.client.post("/auth/login", json={"username": "test-owner", "password": password}).json()
        self.client.headers["Authorization"] = "Bearer " + session["access_token"]
        self.sid, self.frame = market.snapshot()
        self.dates = [d.date().isoformat() for d in market.assessment(self.frame).index]

    def test_snapshot_and_five_day_labels(self):
        self.assertEqual(self.client.get("/snapshot").json()["rows"], 205)
        self.assertEqual(len(market.FACTORS), 19)
        self.assertTrue(self.frame.label.tail(5).isna().all())
        row = self.frame.iloc[100]
        log_return = np.log(self.frame.iloc[105].close / row.close)
        self.assertAlmostEqual(row.future_log_ret, log_return)
        self.assertEqual(int(row.label), 0 if log_return > 0.02 else 2 if log_return < -0.02 else 1)

    def test_future_prices_do_not_change_factor_inputs(self):
        cutoff = self.frame.index[110]
        truncated = market.normalize_bars(pd.read_parquet(settings.DATA / "000001.parquet"))
        truncated = truncated.loc[truncated.trade_date.le(cutoff)]
        recomputed = calc_base_factors(deep_eda_clean(truncated)).iloc[-1]
        self.assertEqual(market.factor_input(self.frame.loc[cutoff]), market.factor_input(recomputed))

    def test_model_request_has_only_the_factor_whitelist(self):
        day = self.frame.index[70].date().isoformat()
        output = {"signal": "平", "reason": "测试响应", "factors": ["rsi_14"]}
        with patch("review.provider.generate_json", return_value=output) as call:
            first = self.client.post("/signal", json={"day": day}).json()
            replay = self.client.post("/signal", json={"day": day}).json()
        self.assertEqual(first["mode"], "live")
        self.assertEqual(replay["mode"], "replay")
        payload = json.loads(call.call_args.args[1])
        self.assertEqual(set(payload["values"]), set(market.FACTORS))
        self.assertEqual(set(payload), {"definitions", "values"})
        self.assertEqual(call.call_count, 1)

    def test_invalid_model_response_is_not_saved(self):
        day = self.frame.index[70].date().isoformat()
        with patch("review.provider.generate_json", return_value={"signal": "资料不足"}):
            self.assertEqual(self.client.post("/signal", json={"day": day}).status_code, 503)
        self.assertNotIn(day, signals.recorded(self.sid))

    def test_fixed_sample_and_baseline_use_identical_dates(self):
        result = research.evaluate(self.frame, {self.dates[1]: {"signal": "涨"}})
        self.assertEqual((result["total"], result["valid"]), (40, 1))
        self.assertEqual(np.asarray(result["confusion"]).sum(), 1)
        actual = next(r["actual"] for r in result["rows"] if r["predicted"] is not None)
        self.assertEqual(result["baseline"]["accuracy"], float(actual == "平"))
        self.assertIsNone(research.evaluate(self.frame, {})["model"]["accuracy"])

    def test_t1_missing_signal_holds_and_both_sides_pay(self):
        d = self.dates
        orders = {d[0]: {"signal": "涨"}, d[2]: {"signal": "平"}}
        bt = research.backtest(self.frame, orders, fee_bps=10)
        self.assertEqual([(t["signal_date"], t["executed"]) for t in bt["trades"]], [(d[0], d[1]), (d[2], d[3])])
        qty = 1 / (self.frame.loc[d[1]].open * 1.001)
        cash = qty * self.frame.loc[d[3]].open * .999
        self.assertAlmostEqual(bt["curve"][-1]["strategy"], cash, places=6)
        self.assertTrue(all(t["fee"] > 0 for t in bt["trades"]))
        self.assertIsNone(research.backtest(self.frame, {})["summary"]["return"])

    def test_bundled_replays_work_without_credentials(self):
        with patch.dict(os.environ, {"DASHSCOPE_API_KEY": ""}), patch("review.provider._sdk", side_effect=AssertionError):
            self.assertEqual(self.client.get("/evaluation").json()["valid"], 40)
            self.assertEqual(self.client.post("/signal", json={"day": self.dates[0]}).json()["mode"], "replay")
            answer = self.client.post("/ask", json={"question": knowledge.FAQ[0], "as_of": self.dates[-1]}).json()
            self.assertIn("1.06%", answer["answer"])
            self.assertEqual(answer["mode"], "replay")
            self.assertIn(22, [s["page"] for s in answer["source_list"]])
            missing = knowledge.ask(knowledge.FAQ[1], self.dates[-1])
            self.assertEqual((missing["answer"], missing["source_list"]), (knowledge.EMPTY, []))

    def test_disclosure_cutoff_and_dates(self):
        self.assertEqual(self.client.get("/documents", params={"as_of": "2025-03-14"}).json(), [])
        self.assertEqual(knowledge.ask("测试问题", "2025-03-14")["mode"], "no_documents")
        self.assertEqual(self.client.get("/factors", params={"day": "2020-01-01"}).status_code, 422)
        self.assertEqual(self.client.get("/factors", params={"day": self.dates[0], "factor": "label"}).status_code, 422)
        self.assertEqual(self.client.get("/backtest", params={"fee_bps": -1}).status_code, 422)

    def test_document_ingest_retry_is_idempotent(self):
        params = dict(data={"published": "2026-11-01"}, files={"file": ("note.txt", "教学数据".encode(), "text/plain")})
        with patch("review.provider.get_embeddings", side_effect=ModelError("模拟临时中断")):
            self.assertEqual(self.client.post("/upload", **params).status_code, 503)
        with patch("review.provider.get_embeddings", return_value=np.array([[.5, .4]])) as embed:
            first = self.client.post("/upload", **params)
            second = self.client.post("/upload", **params)
        self.assertEqual(first.status_code, 200)
        self.assertEqual(first.json()["doc_id"], second.json()["doc_id"])
        self.assertEqual(embed.call_count, 1)
        doc_id = first.json()["doc_id"]
        self.assertEqual(self.client.get(f"/documents/{doc_id}/original").content, "教学数据".encode())
        self.assertNotIn(doc_id, [row["id"] for row in knowledge.documents("2026-10-31")])

    def test_bad_citation_cannot_be_cached(self):
        with (
            patch("review.provider.get_embeddings", return_value=np.ones((1, 1024), dtype=np.float32)),
            patch("review.provider.generate_json", return_value={"answer": "测试", "sources": [999]}),
        ):
            res = self.client.post("/ask", json={"question": "验证引用编号", "as_of": self.dates[0]})
        self.assertEqual(res.status_code, 503)


if __name__ == "__main__":
    unittest.main()
