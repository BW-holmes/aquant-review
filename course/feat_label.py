# feat_label.py
import pandas as pd
import numpy as np
from . import config

def build_3class_label(df: pd.DataFrame, *, predict_n_days=None, label_thresh=None) -> pd.DataFrame:
    """构造未来 N 日收益，生成三分类 label
    0: 涨, 1: 平, 2: 跌
    """
    days = config.PREDICT_N_DAYS if predict_n_days is None else predict_n_days
    threshold = config.LABEL_THRESH if label_thresh is None else label_thresh
    if type(days) is not int or days < 1:
        raise ValueError("预测周期须为正整数个交易日。")
    if not np.isfinite(threshold) or threshold < 0:
        raise ValueError("标签阈值须为有限的非负数。")
    df = df.copy().sort_values("trade_date")
    future = df[["trade_date", "close"]].shift(-days)
    df["label_known_on"] = future["trade_date"]
    df["future_log_ret"] = np.log(future["close"] / df["close"])

    def label_func(r):
        if pd.isna(r):
            return np.nan
        if r > threshold:
            return 0
        elif r < -threshold:
            return 2
        else:
            return 1

    df["label"] = df["future_log_ret"].apply(label_func)
    config.logger.info(f"标签构造完成，预期周期 {days}，阈值 ±{threshold}")
    return df
