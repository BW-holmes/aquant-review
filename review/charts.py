import json

import pandas as pd
from pyecharts import options as opts
from pyecharts.charts import Kline
from streamlit_echarts import st_echarts

UP = "#FE8788"
DOWN = "#50CBB1"
GOLD = "#E8BD76"
GRID = "#283845"
MUTED = "#A0B6C3"


def axis(kind, **overrides):
    return {"type": kind, "axisLabel": {"color": MUTED}, "axisLine": {"lineStyle": {"color": GRID}},
            "splitLine": {"show": kind == "value", "lineStyle": {"color": GRID}}, **overrides}


def base():
    return {"animation": False, "textStyle": {"color": MUTED}, "backgroundColor": "transparent",
            "tooltip": {"trigger": "axis", "backgroundColor": "#162835", "borderColor": GRID,
                        "textStyle": {"color": "#E5EDF1"}, "axisPointer": {"type": "cross"}},
            "legend": {"top": 4, "textStyle": {"color": MUTED}}, "grid": {"left": 58, "right": 25, "top": 46, "bottom": 35}}


def candlesticks(rows, window=None):
    full = pd.DataFrame(rows)
    df = full if window is None else full.tail(window)
    days = df.date.tolist()
    series = Kline().add_xaxis(days).add_yaxis(
        "日 K", df[["open", "close", "low", "high"]].values.tolist(),
        itemstyle_opts=opts.ItemStyleOpts(color=UP, color0=DOWN, border_color=UP, border_color0=DOWN))
    cfg = base()
    cfg["series"] = json.loads(series.dump_options())["series"]
    for period, color in ((5, GOLD), (20, "#88B5FF")):
        avg = full.close.rolling(period).mean().loc[df.index]
        cfg["series"].append({"name": f"MA{period}", "type": "line", "showSymbol": False,
                              "data": [None if pd.isna(v) else round(v, 3) for v in avg],
                              "itemStyle": {"color": color}, "lineStyle": {"width": 1.6}})
    cfg["grid"] = [{"left": 60, "right": 26, "top": 48, "height": "52%"},
                   {"left": 60, "right": 26, "top": "70%", "height": "14%"}]
    cfg["xAxis"] = [axis("category", data=days, axisLabel={"show": False}, boundaryGap=True),
                    axis("category", data=days, gridIndex=1, boundaryGap=True, axisLabel={"color": MUTED})]
    cfg["yAxis"] = [axis("value", scale=True),
                    axis("value", scale=True, gridIndex=1, splitNumber=2, name="万手", nameTextStyle={"color": MUTED})]
    cfg["series"].append({"name": "成交量", "type": "bar", "xAxisIndex": 1, "yAxisIndex": 1,
                          "data": [{"value": round(r["volume"] / 10000, 2),
                                    "itemStyle": {"color": UP if r["close"] >= r["open"] else DOWN}} for r in df.to_dict("records")]})
    cfg["dataZoom"] = [{"type": "inside", "xAxisIndex": [0, 1]}, {"type": "slider", "xAxisIndex": [0, 1],
                       "bottom": 0, "height": 18, "borderColor": GRID, "textStyle": {"color": MUTED}}]
    st_echarts(cfg, height="430px", key="price_chart")


def line_chart(rows, columns, key, selected=None):
    cfg = base()
    days = [r["date"] for r in rows]
    cfg.update({"xAxis": axis("category", data=days, boundaryGap=False), "yAxis": axis("value", scale=True),
                "color": [DOWN, GOLD, "#88B5FF"], "series": []})
    for field, label in columns:
        cfg["series"].append({"name": label, "type": "line", "showSymbol": False,
                              "data": [r[field] for r in rows], "lineStyle": {"width": 2.5}})
    if selected in days:
        cfg["series"][0]["markLine"] = {"symbol": "none", "label": {"show": False},
                                        "lineStyle": {"color": MUTED, "type": "dashed"}, "data": [{"xAxis": selected}]}
    st_echarts(cfg, height="315px", key=key)
