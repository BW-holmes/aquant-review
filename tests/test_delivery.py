import json
import os
import secrets
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from review import auth, refresh, settings


class RefreshTests(unittest.TestCase):
    def test_fallback_and_failed_replacement_preserve_valid_history(self):
        sample = pd.read_parquet(settings.DATA / "000001.parquet")
        with (
            tempfile.TemporaryDirectory() as folder,
            patch.object(refresh, "RUNTIME", Path(folder)),
            patch.object(refresh, "fetch_single_stock_day_kline", side_effect=RuntimeError("主源暂不可用")),
            patch.object(refresh, "baostock_history", side_effect=[sample, sample.head(10)]) as fallback,
        ):
            refresh.refresh("2026-01-05", "2026-11-10")
            saved = Path(folder) / "market.parquet"
            original = saved.read_bytes()
            with self.assertRaisesRegex(ValueError, "至少需要"):
                refresh.refresh("2026-01-05", "2026-11-10")
            self.assertEqual(saved.read_bytes(), original)
            self.assertEqual(len(list(Path(folder).glob("*.parquet"))), 1)
            self.assertEqual(fallback.call_count, 2)


class MCPTests(unittest.IsolatedAsyncioTestCase):
    async def test_stdio_lists_seven_tools_and_reads_a_real_quote(self):
        with tempfile.TemporaryDirectory() as folder:
            with patch.object(settings, "RUNTIME", Path(folder)):
                auth.initialize()
                password = secrets.token_urlsafe(24)
                auth.register("mcp-reader", password, password)
                token = auth.login("mcp-reader", password)["access_token"]
            safe_env = {k: os.environ[k] for k in ("SYSTEMROOT", "WINDIR", "PATH", "TEMP", "TMP") if k in os.environ}
            params = StdioServerParameters(
                command=sys.executable, args=["-B", "-m", "review.mcp_server"], cwd=str(settings.ROOT),
                env={**safe_env, "AQUANT_RUNTIME_DIR": folder, "AQUANT_MCP_TOKEN": token,
                     "DASHSCOPE_API_KEY": "", "PYTHONUTF8": "1"},
            )
            async with stdio_client(params) as (reader, writer), ClientSession(reader, writer) as client:
                await client.initialize()
                tools = await client.list_tools()
                self.assertEqual({t.name for t in tools.tools}, {
                    "get_snapshot", "get_quote", "get_factors", "get_signal", "get_evaluation", "run_backtest", "ask_report",
                })
                result = await client.call_tool("get_quote", {"day": "2026-09-01"})
                self.assertFalse(result.isError)
                quote = json.loads(result.content[0].text)
                self.assertEqual(quote["date"], "2026-09-01")
                self.assertGreater(quote["close"], 0)
                restricted = await client.call_tool("ask_report", {"question": "新的研究问题", "as_of": "2026-11-03"})
                self.assertTrue(restricted.isError)
                with patch.object(settings, "RUNTIME", Path(folder)):
                    auth.logout(token)
                expired = await client.call_tool("get_snapshot", {})
                self.assertTrue(expired.isError)
