import hashlib
import io
from functools import lru_cache

import numpy as np
import pandas as pd

from course.eda_clean import deep_eda_clean
from course.feat_base import calc_base_factors
from course.feat_label import build_3class_label
from course.feat_slide import add_slide_features
from .settings import DATA, RUNTIME, SYMBOL

FACTORS = {
    "ma5_ratio": "5 日均线偏离", "ma10_ratio": "10 日均线偏离", "ma20_ratio": "20 日均线偏离",
    "macd_hist": "MACD 柱", "rsi_14": "14 日 RSI", "boll_pos": "布林带位置",
    "boll_width": "布林带宽度", "atr_14": "14 日 ATR", "vol_ratio": "5 日量比",
    "turnover": "换手率（%）", "mom_10": "10 日动量", "ret_vol_5": "5 日波动率",
    "obv": "能量潮 OBV", "cci_20": "20 日 CCI", "willr_14": "14 日威廉指标",
    "sar_ratio": "SAR 相对价格", "adx_14": "14 日 ADX", "simple_ret": "当日简单收益",
    "amplitude": "日内振幅",
}
PRICE_COLS = ["open", "high", "low", "close", "volume", "amount", "turnover"]


def normalize_bars(frame):
    required = ["symbol", "trade_date", *PRICE_COLS]
    df = frame[required].copy()
    df["symbol"] = df["symbol"].astype(str).str.zfill(6)
    df["trade_date"] = pd.to_datetime(df["trade_date"], errors="raise").dt.normalize()
    df[PRICE_COLS] = df[PRICE_COLS].apply(pd.to_numeric, errors="raise").astype(float)
    if df.empty or set(df.symbol) != {SYMBOL} or df.trade_date.isna().any():
        raise ValueError("行情需包含所选股票的有效交易日期。")
    price = df[["open", "high", "low", "close"]]
    if not np.isfinite(price).all().all() or (price <= 0).any().any():
        raise ValueError("行情价格缺失或小于等于零。")
    if ((df.high < price.max(axis=1)) | (df.low > price.min(axis=1)) | (df.volume < 0)).any():
        raise ValueError("行情高低价或成交量不一致。")
    return df.drop_duplicates(["symbol", "trade_date"], keep="last").sort_values("trade_date").reset_index(drop=True)


@lru_cache(maxsize=3)
def _build(contents):
    bars = normalize_bars(pd.read_parquet(io.BytesIO(contents)))
    # 停牌行不参与交易日窗口。原始行情缺口保留在快照中。
    trading = bars.loc[bars.volume.gt(0)].copy()
    if len(trading) < 34:
        raise ValueError("行情不足以计算 MACD，至少需要 34 个可交易日。")
    clean = deep_eda_clean(trading)
    features = calc_base_factors(clean)
    full = build_3class_label(features).replace([np.inf, -np.inf], np.nan)
    full = full.set_index("trade_date", drop=False)
    return hashlib.sha256(contents).hexdigest(), full


def snapshot():
    path = RUNTIME / "market.parquet"
    if not path.exists():
        path = DATA / "000001.parquet"
    return _build(path.read_bytes())


def factor_input(row):
    values = row[list(FACTORS)]
    if values.isna().any():
        raise ValueError("该交易日仍在指标预热期，请选择较晚的日期。")
    return {name: float(round(value, 7)) for name, value in values.items()}


def date_row(frame, day):
    key = pd.Timestamp(day)
    if key not in frame.index:
        raise ValueError("该日期不在当前快照的可交易日中。")
    return frame.loc[key]


def assessment(frame, size=40):
    ready = frame.dropna(subset=[*FACTORS, "label"])
    return ready.tail(size)


def windows(frame, day, factor):
    if factor not in FACTORS:
        raise ValueError("未知因子。")
    values = add_slide_features(frame.loc[:pd.Timestamp(day)], columns=[factor]).iloc[-1]
    return [{"窗口": w, **{label: rounded(values[f"{factor}_w{w}_{suffix}"]) for label, suffix in
            [("均值", "mean"), ("标准差", "std"), ("最小值", "min"), ("最大值", "max"), ("中位数", "median"), ("分位排名", "q")]}}
            for w in (5, 10, 20)]


def rounded(value):
    return None if pd.isna(value) else round(float(value), 7)
