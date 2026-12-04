import hashlib
import io
from functools import lru_cache

import numpy as np
import pandas as pd

from course import config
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
# 课堂 feat_base.py 中各指标最早能得到结果的交易日序号（含当天）。
MIN_FACTOR_BARS = {
    "ma5_ratio": 5, "ma10_ratio": 10, "ma20_ratio": 20, "macd_hist": 34,
    "rsi_14": 15, "boll_pos": 20, "boll_width": 20, "atr_14": 15,
    "vol_ratio": 5, "turnover": 1, "mom_10": 11, "ret_vol_5": 6, "obv": 1,
    "cci_20": 20, "willr_14": 14, "sar_ratio": 2, "adx_14": 28,
    "simple_ret": 2, "amplitude": 1,
}


def normalize_bars(frame):
    required = ["symbol", "trade_date", *PRICE_COLS]
    missing = [column for column in required if column not in frame]
    if missing:
        raise ValueError("行情快照缺少必需字段：" + "、".join(missing) + "。")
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
def _build_for_rules(contents, predict_n_days, label_thresh):
    bars = normalize_bars(pd.read_parquet(io.BytesIO(contents)))
    # 停牌行不参与交易日窗口。原始行情缺口保留在快照中。
    trading = bars.loc[bars.volume.gt(0)].copy()
    if len(trading) < 34:
        raise ValueError("行情不足以计算 MACD，至少需要 34 个可交易日。")
    clean = deep_eda_clean(trading)
    features = calc_base_factors(clean)
    full = build_3class_label(features, predict_n_days=predict_n_days, label_thresh=label_thresh)
    full = full.replace([np.inf, -np.inf], np.nan)
    full = full.set_index("trade_date", drop=False)
    return hashlib.sha256(contents).hexdigest(), full


def _build(contents):
    return _build_for_rules(contents, config.PREDICT_N_DAYS, config.LABEL_THRESH)


def snapshot():
    path = RUNTIME / "market.parquet"
    if not path.exists():
        path = DATA / "000001.parquet"
    return _build(path.read_bytes())


def factor_issue(row, trading_days=None):
    source, warming, undefined = [], [], []
    for key, label in FACTORS.items():
        if pd.notna(row[key]) and np.isfinite(row[key]):
            continue
        field = f"{label} ({key})"
        if key == "turnover":  # 唯一直接取自行情、可为空的输入因子。
            source.append(field)
        elif trading_days is not None and trading_days < MIN_FACTOR_BARS[key]:
            warming.append(field)
        else:
            undefined.append(field)
    reasons = []
    if source:
        reasons.append("当日行情源字段缺失或无效：" + "、".join(source))
    if warming:
        reasons.append(f"历史数据不足（截至当日共 {trading_days} 个交易日），仍在指标预热期：" + "、".join(warming))
    if undefined:
        reasons.append("指标未能算出有限数值：" + "、".join(undefined))
    return "。".join(reasons) + "。" if reasons else None


def factor_input(row, trading_days=None):
    issue = factor_issue(row, trading_days)
    if issue:
        raise ValueError(issue)
    return {name: float(round(row[name], 7)) for name in FACTORS}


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
