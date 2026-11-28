# feat_slide.py
import pandas as pd
from .config import ROLL_WINDOWS, logger

def add_slide_features(df: pd.DataFrame, columns=None) -> pd.DataFrame:
    """对基础因子增加滑动窗口统计特征"""
    df = df.copy()

    # 基础因子列
    base_factor_cols = [
        "ma5_ratio", "ma10_ratio", "ma20_ratio", "macd_hist", "rsi_14",
        "boll_pos", "boll_width", "atr_14", "vol_ratio", "turnover",
        "mom_10", "ret_vol_5", "obv", "cci_20", "willr_14",
        "sar_ratio", "adx_14", "simple_ret", "amplitude"
    ]
    for w in ROLL_WINDOWS:
        for col in (base_factor_cols if columns is None else columns):
            if col not in df.columns:
                continue

            df[f"{col}_w{w}_mean"] = df[col].rolling(w).mean()
            df[f"{col}_w{w}_std"] = df[col].rolling(w).std()
            df[f"{col}_w{w}_max"] = df[col].rolling(w).max()
            df[f"{col}_w{w}_min"] = df[col].rolling(w).min()
            df[f"{col}_w{w}_median"] = df[col].rolling(w).median()

            # 窗口内分数排名
            df[f"{col}_w{w}_q"] = df[col].rolling(w).rank(pct=True)

    logger.info(f"滑窗特征生成完毕，窗口：{ROLL_WINDOWS}")
    return df
