# feat_base.py
import pandas as pd
import talib
from .config import logger

def calc_base_factors(df: pd.DataFrame) -> pd.DataFrame:
    """输入单只标的、按照交易日期升序的K线df
    输出：追加19个基础量价因子
    """
    df = df.copy().sort_values("trade_date").reset_index(drop=True)
    if len(df) < 20:
        logger.warning(f"标的 {df['symbol'].iloc[0]} 样本不足，跳过因子计算")
        return df

    # 均线类 1-3
    ma5 = talib.SMA(df["close"], timeperiod=5)
    ma10 = talib.SMA(df["close"], timeperiod=10)
    ma20 = talib.SMA(df["close"], timeperiod=20)
    df["ma5_ratio"] = df["close"] / ma5 - 1
    df["ma10_ratio"] = df["close"] / ma10 - 1
    df["ma20_ratio"] = df["close"] / ma20 - 1

    # 4. MACD
    dif, dea, macd_hist = talib.MACD(df["close"], fastperiod=12, slowperiod=26, signalperiod=9)
    df["macd_hist"] = macd_hist

    # 5. RSI
    df["rsi_14"] = talib.RSI(df["close"], timeperiod=14)

    # 6/7 BOLL
    boll_up, boll_mid, boll_low = talib.BBANDS(df["close"], timeperiod=20)
    df["boll_pos"] = (df["close"] - boll_low) / (boll_up - boll_low)
    df["boll_width"] = (boll_up - boll_low) / boll_mid

    # 8. ATR 14
    df["atr_14"] = talib.ATR(df["high"], df["low"], df["close"], timeperiod=14)
    # 9. 量比
    vol_ma5 = talib.SMA(df["volume"], timeperiod=5)
    df["vol_ratio"] = df["volume"] / vol_ma5
    # 10. 换手率
    df["turnover"] = df["turnover"]
    # 11. 动量
    df["mom_10"] = df["close"] / df["close"].shift(10) - 1
    # 12. 短期波动率
    df["ret_vol_5"] = df["log_return"].rolling(5).std()
    # 13. OBV
    df["obv"] = talib.OBV(df["close"], df["volume"])
    # 14. CCI
    df["cci_20"] = talib.CCI(df["high"], df["low"], df["close"], timeperiod=20)
    # 15. 威廉指标
    df["willr_14"] = talib.WILLR(df["high"], df["low"], df["close"], timeperiod=14)
    # 16. SAR
    sar = talib.SAR(df["high"], df["low"])
    df["sar_ratio"] = sar / df["close"] - 1
    # 17. ADX
    df["adx_14"] = talib.ADX(df["high"], df["low"], df["close"], timeperiod=14)
    # 18. 当日简单收益
    df["simple_ret"] = df["simple_return"]
    # 19. 日内振幅
    df["amplitude"] = (df["high"] - df["low"]) / df["close"]

    return df
