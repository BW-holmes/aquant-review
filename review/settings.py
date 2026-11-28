import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
if os.getenv("AQUANT_ENV_FILE"):
    load_dotenv(ROOT / os.environ["AQUANT_ENV_FILE"])

DATA = ROOT / "data"
RUNTIME = Path(os.getenv("AQUANT_RUNTIME_DIR", str(ROOT / ".runtime")))
MODEL = os.getenv("DASHSCOPE_MODEL", "qwen-plus")
EMBEDDING_MODEL = os.getenv("DASHSCOPE_EMBEDDING_MODEL", "text-embedding-v3")
PROMPT_VERSION = "factors19-v1"
SYMBOL = "000001"
STOCK_NAME = "平安银行"
LABELS = ("涨", "平", "跌")
API_URL = os.getenv("AQUANT_API_URL", "http://127.0.0.1:8000").rstrip("/")


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@contextmanager
def database():
    RUNTIME.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(RUNTIME / "review.sqlite3", timeout=30)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys=ON")
    try:
        with connection:
            yield connection
    finally:
        connection.close()
