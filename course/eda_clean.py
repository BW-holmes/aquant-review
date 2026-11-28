# eda_clean.py
import pandas as pd
import numpy as np
from .config import logger

def calc_return(df: pd.DataFrame) -> pd.DataFrame:
    """计算对数收益率、简单收益率"""
 # 按交易日期升序排序，保证时间序列顺序正确
    df = df.sort_values("trade_date")
    # 计算对数收益率：ln(当前收盘价/上期收盘价)
    df["log_return"] = np.log(df["close"] / df["close"].shift(1))
    # 简单收益率：当前收盘价/上期收盘价 - 1
    df["simple_return"] = df["close"] / df["close"].shift(1) - 1
    return df

def mark_outlier_3sigma(df: pd.DataFrame, col = "log_return") -> pd.DataFrame:
    """标记离群点，只标记、不清洗"""
    if df.empty:
        return df
    # 计算序列均值
    mu = df[col].mean()
    # 计算标准差
    sigma = df[col].std()
    # 下边界：均值 - 3 * sigma
    threshold_low = mu - 3 * sigma
    # 上边界：均值 + 3 * sigma
    threshold_high = mu + 3 * sigma
    # 判断是否存在异常数据：不在[low, high]
    df["is_outlier"] = ~df[col].between(threshold_low, threshold_high)
    # 记录日志
    logger.info(f"标记异常样本数量: {df['is_outlier'].sum()}")
    return df

def deep_eda_clean(df: pd.DataFrame, fill_strategy: str="none", min_vol=None):
    """
    EDA 深度清洗入口
    :param df: 待处理的数据表
    :param fill_strategy: 填充策略（none/ffill）
    :param min_vol: 最低日均成交量过滤阈值
    """
    if df.empty:
        return df
    # 1. 计算对数收益率和简单收益率
    df = calc_return(df)
 # 2. 缺失值的填充逻辑
    if fill_strategy == "ffill":
        df["log_return"] = df["log_return"].ffill()
    elif fill_strategy == "none":
        pass # 不做任何填充，保留原始缺失
    # 3. 流动性判定：标记整体日均成交量不足的标的
    if min_vol is not None:
        # 计算该标的的全周期平均成交量
        avg_vol = df["volume"].mean()
        # 对平均成交量小于阈值的，标记为低流动性标的
        df["is_low_liquid"] = avg_vol < min_vol
    else: # 若没有提供最低成交量阈值，则全部标记为非低流动性标的
        df["is_low_liquid"] = False
 # 4. 使用3sigma规则对收益率异常点打标签
    df = mark_outlier_3sigma(df, col="log_return")
    # 5. 成交量为零或缺失时标记为停牌。
    df["is_suspend"] = df["volume"].fillna(0).le(0)
    return df
