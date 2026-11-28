from pathlib import Path

from loguru import logger

PREDICT_N_DAYS = 5
LABEL_THRESH = 0.02
ROLL_WINDOWS = [5, 10, 20]
RETRY_TIMES = 3
RETRY_WAIT = 2
DAY_KLINE_PATH = Path(__file__).resolve().parents[1] / ".runtime" / "day_kline"
