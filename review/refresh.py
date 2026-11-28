"""刷新本地行情快照，主源 AKShare，备源 BaoStock。"""
import argparse
import os
import tempfile
from datetime import date
from pathlib import Path

import pandas as pd

from course.akshare_base import clean_day_kline, fetch_single_stock_day_kline
from .market import _build, normalize_bars
from .settings import RUNTIME, SYMBOL


def baostock_history(start, end):
    import baostock as bs

    login = bs.login()
    if login.error_code != "0":
        raise ValueError("BaoStock 登录失败。")
    try:
        fields = "date,open,high,low,close,volume,amount,turn,tradestatus"
        result = bs.query_history_k_data_plus("sz." + SYMBOL, fields, start_date=start, end_date=end,
                                              frequency="d", adjustflag="2")
        rows = []
        while result.error_code == "0" and result.next():
            rows.append(result.get_row_data())
        if result.error_code != "0" or not rows:
            raise ValueError("BaoStock 没有返回所选区间的行情。")
        frame = pd.DataFrame(rows, columns=fields.split(","))
        frame = frame.loc[frame.tradestatus.eq("1")].rename(columns={"date": "trade_date", "turn": "turnover"})
        frame["symbol"] = SYMBOL
        frame["volume"] = pd.to_numeric(frame["volume"]) / 100  # 股转为主源使用的手
        return frame
    finally:
        bs.logout()


def refresh(start, end):
    if date.fromisoformat(start) > date.fromisoformat(end):
        raise ValueError("开始日期晚于结束日期。")
    try:
        raw = fetch_single_stock_day_kline(SYMBOL, start.replace("-", ""), end.replace("-", ""))
        frame = normalize_bars(clean_day_kline(raw))
        source = "AKShare"
    except Exception:
        frame = normalize_bars(baostock_history(start, end))
        source = "BaoStock"
    RUNTIME.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=RUNTIME, suffix=".parquet", delete=False) as tmp:
        path = Path(tmp.name)
    try:
        frame.to_parquet(path, index=False)
        _build(path.read_bytes())  # 检查新快照能完成下游计算再替换
        os.replace(path, RUNTIME / "market.parquet")
    finally:
        path.unlink(missing_ok=True)
    print(f"{source} 行情已保存，共 {len(frame)} 条。")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("start", help="YYYY-MM-DD")
    parser.add_argument("end", help="YYYY-MM-DD")
    args = parser.parse_args()
    refresh(args.start, args.end)
