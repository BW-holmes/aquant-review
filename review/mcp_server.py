from datetime import date

from mcp.server.fastmcp import FastMCP

from . import knowledge, service

mcp = FastMCP("A股课堂投研")


@mcp.tool()
def get_snapshot() -> dict:
    """查看当前股票、快照、交易日和已保存信号覆盖数。"""
    info = service.overview()
    return {k: v for k, v in info.items() if k not in {"dates", "eval_dates", "factors"}}


@mcp.tool()
def get_quote(day: date) -> dict:
    """读取指定历史交易日的行情。"""
    return service.market_history(day.isoformat())["rows"][-1]


@mcp.tool()
def get_factors(day: date, factor: str = "rsi_14") -> dict:
    """读取19项因子以及选定因子的三个滚动窗口统计。"""
    return service.factors(day.isoformat(), factor)


@mcp.tool()
def get_signal(day: date) -> dict:
    """读取已保存的 API 信号、因子输入和事后标签。"""
    return service.signal_view(day.isoformat())


@mcp.tool()
def get_evaluation() -> dict:
    """读取固定历史区间和全猜平基线的准确率、Macro-F1 与混淆矩阵。"""
    return service.assessment_result()


@mcp.tool()
def run_backtest(fee_bps: float = 10) -> dict:
    """按单边模拟费率重算 T+1 历史净值与逐笔交易。"""
    return service.simulation(fee_bps)


@mcp.tool()
def ask_report(question: str, as_of: date) -> dict:
    """查询截至指定日期已披露的年报。新问题使用后端配置的模型 API。"""
    return knowledge.ask(question, as_of.isoformat())


if __name__ == "__main__":
    service.initialize()
    mcp.run(transport="stdio")
