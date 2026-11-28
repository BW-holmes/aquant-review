# akshare_base 获取A股数据进行入库操作
import akshare as ak
import pandas as pd
# 重试库导入装饰器所需的工具：重试、停止策略、等待策略
from tenacity import retry, stop_after_attempt, wait_fixed
# 从配置文件导入日志对象，重试次数，重试间隔，k线数据存储路径
from .config import logger, RETRY_TIMES, RETRY_WAIT, DAY_KLINE_PATH

# 重试装饰器：达到最大重试次数后停止，每次重试间隔时长
@retry(stop=stop_after_attempt(RETRY_TIMES), wait=wait_fixed(RETRY_WAIT))
def fetch_single_stock_day_kline(
    symbol: str,  # 股票代码
    start_date: str = "20200101",  # 起始日期
    end_date: str = "20251231",  # 结束日期
    adjust: str = "qfq"  # 复权方式，默认为前复权 qfq
) -> pd.DataFrame:
    """
    抓取单只股票日线数据
    """
    df = ak.stock_zh_a_hist(
        symbol=symbol,  # 股票代码
        period="daily",  # 周期：daily表示日线
        start_date=start_date,
        end_date=end_date,
        adjust=adjust, timeout=15
    )
    # 判断返回数据不为空
    if df.empty:
        logger.warning(f"{symbol} 无有效数据")
        return pd.DataFrame()  # 返回空数据框
    # 在数据集中新增一列，存入股票代码
    df["symbol"] = symbol
    return df

# 定义日线数据清洗函数
def clean_day_kline(df: pd.DataFrame) -> pd.DataFrame:
    """
    日线数据标准化清洗
    """
    if df.empty:
        return df
    # 1. 重命名列为英文标准字段（方便量化及AI训练）
    rename_map = {
        "日期": "trade_date",
        "开盘": "open",
        "收盘": "close",
        "最高": "high",
        "最低": "low",
        "成交量": "volume",
        "成交额": "amount",
        "涨跌幅": "pct_chg",
        "涨跌额": "change",
        "换手率": "turnover",
    }
    # 根据映射关系修改数据表中的列名
    df = df.rename(columns=rename_map)

    # 2.日期和时间格式化
    df["trade_date"] = pd.to_datetime(df["trade_date"])

    # 3.统一数字字段浮点
    float_cols = ["open", "close", "high", "low", "volume", "amount", "pct_chg", "turnover"]
    # 遍历每个需要转换的列
    for col in float_cols:
        if col in df.columns:
            # 转换数值，转换失败的数值都置为 NaN
            df[col] = pd.to_numeric(df[col], errors="coerce")

    # 4. 过滤异常数值（价格为0，或成交量异常）
    # 只保留最高价和最低价都大于0的有效行情记录
    df = df[(df["high"] > 0) & (df["low"] > 0)]

    # 5. 增加数据分区字段
    # 在parquet存储字段中新增交易年份和月份
    df["year"] = df["trade_date"].dt.year
    df["month"] = df["trade_date"].dt.month

    # 6. 排序：根据交易日期升序排序，并且重置行索引
    df = df.sort_values("trade_date").reset_index(drop=True)

    # 返回清洗完毕的行情数据
    return df

# 定义数据存储函数，将清洗后的数据结果写入 Parquet 数据库
def save_to_parquet(df: pd.DataFrame, save_path: str):
    if df.empty:
        return
    df.to_parquet(
        save_path,  # 存入文件路径
        partition_cols=["year", "month"], # 使用年份和月份做文件分区
        engine="pyarrow", # 底层存储引擎使用 pyarrow
        compression="snappy", # 对数据进行 snappy 压缩
        index=False # 禁止Pandas行索引写入文件
    )
    logger.info(f"Parquet写入数据完成: {save_path}")


if __name__ == '__main__':
    # 1. 抓取数据
    raw_df = fetch_single_stock_day_kline(
        symbol="000001",
        start_date="20260101",
        end_date="20261110"
    )
    # 2. 清洗标准化
    clean_df = clean_day_kline(raw_df)
    # 3. 入库
    save_to_parquet(clean_df, DAY_KLINE_PATH)
    # 打印数据前几行
    print(clean_df.head())
