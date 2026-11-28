# feat_label.py
import pandas as pd
import numpy as np
from .config import PREDICT_N_DAYS, LABEL_THRESH, logger

def build_3class_label(df: pd.DataFrame) -> pd.DataFrame:
    """构造未来 N 日收益，生成三分类 label
    0: 涨, 1: 平, 2: 跌
    """
    df = df.copy().sort_values("trade_date")
    # 未来N日对数收益率
    df["future_log_ret"] = np.log(df["close"].shift(-PREDICT_N_DAYS) / df["close"])

    def label_func(r):
        if pd.isna(r):
            return np.nan
        if r > LABEL_THRESH:
            return 0
        elif r < -LABEL_THRESH:
            return 2
        else:
            return 1

    df["label"] = df["future_log_ret"].apply(label_func)
    logger.info(f"标签构造完成，预期周期 {PREDICT_N_DAYS}，阈值 ±{LABEL_THRESH}")
    return df
