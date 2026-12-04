from uuid import uuid4

import httpx
import pandas as pd
import streamlit as st
from streamlit.components.v1 import declare_component

from review.auth import ROLE_NAMES, can_research
from review.charts import candlesticks, line_chart
from review.knowledge import FAQ
from review.settings import API_URL, ROOT

st.set_page_config(page_title="A 股复盘台", page_icon="📈", layout="wide")

course_page = declare_component("course_pages", path=str(ROOT / "vue-by-vite" / "dist"))


class ApiError(Exception):
    pass


def api(path, method="GET", *, raw=False, **kwargs):
    token = st.session_state.get("access_token")
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    try:
        with httpx.Client(base_url=API_URL, headers=headers, timeout=90, trust_env=False) as client:
            res = client.request(method, path, **kwargs)
    except httpx.RequestError as exc:
        raise ApiError("连接后端超时或服务尚未启动。请使用 python run.py 启动项目。") from exc
    if not res.is_success:
        if res.status_code == 401 and token:
            st.session_state.clear()
            st.session_state["auth_notice"] = "会话已结束，请重新登录。"
            st.rerun()
        try:
            message = res.json().get("detail")
        except ValueError:
            message = None
        raise ApiError(message if isinstance(message, str) else f"请求失败（HTTP {res.status_code}）。")
    if raw:
        return res.content
    return res.json() if res.content else None


def login_page():
    _, column, _ = st.columns([1, 1.5, 1])
    with column:
        st.title("A 股复盘台")
        notice = st.session_state.pop("auth_notice", None)
        if notice:
            st.info(notice)
        if "auth_form_id" not in st.session_state:
            st.session_state["auth_form_id"] = uuid4().hex
        event = course_page(screen="auth", api_url=API_URL, key=st.session_state["auth_form_id"])
        if event and event.get("event") == "login" and event.get("token"):
            st.session_state.clear()
            st.session_state["access_token"] = event["token"]
            st.rerun()


def accounts_page():
    st.title("账号管理")
    accounts = api("/admin/users")
    table = [{"用户名": row["username"], "当前角色": ROLE_NAMES[row["role"]]} for row in accounts]
    st.dataframe(table, hide_index=True)
    target = st.selectbox("选择账号", accounts, format_func=lambda user: user["username"])
    roles = list(ROLE_NAMES)
    with st.form(f"change_role_{target['id']}_{target['role']}"):
        role = st.selectbox("分配角色", roles, index=roles.index(target["role"]), format_func=ROLE_NAMES.get)
        st.caption("角色变更后，该用户已有的网页和 MCP 会话将失效。")
        submit = st.form_submit_button("保存角色", type="primary")
    if submit:
        if role == target["role"]:
            st.info("该账号已是所选角色。")
            return
        api(f"/admin/users/{target['id']}/role", "PATCH", json={"role": role})
        st.session_state["role_notice"] = f"已将 {target['username']} 的角色设为{ROLE_NAMES[role]}。"
        st.rerun()
    if "role_notice" in st.session_state:
        st.success(st.session_state.pop("role_notice"))


def document_source(label, url, doc_id, filename, key, page=None):
    if url:
        st.link_button(label, f"{url}#page={page}" if page else url)
    elif st.button(f"读取原件 · {label}", key=f"read_{key}"):
        content = api(f"/documents/{doc_id}/original", raw=True)
        st.download_button("下载原件", content, file_name=filename, key=f"download_{key}", on_click="ignore")


def pct(value):
    return "—" if value is None else f"{value:.2%}"


def number(value, places=2):
    return "—" if value is None else f"{value:,.{places}f}"


def download(df, filename):
    st.download_button("下载 CSV", df.to_csv(index=False).encode("utf-8-sig"), filename, "text/csv")


def quote_page(day):
    data = api("/market", params={"day": day})
    rows = data["rows"]
    last = rows[-1]
    a, b, c, d = st.columns(4)
    a.metric("收盘价 · 元", number(last["close"]), pct(last["simple_return"]), delta_color="inverse")
    b.metric("日内最高 / 最低", f"{last['high']:.2f} / {last['low']:.2f}")
    c.metric("成交量 · 万手", number(last["volume"] / 10000))
    d.metric("换手率", number(last["turnover"]) + "%")
    with st.container(border=True):
        left, right = st.columns([3, 1])
        left.subheader("日 K 与成交量")
        period = right.selectbox("显示窗口", [60, 120, 205], format_func=lambda n: "全部" if n == 205 else f"近 {n} 个交易日")
        candlesticks(rows, None if period == 205 else period)
    with st.expander("行情记录与统计"):
        st.caption(f"截至所选日共 {len(rows)} 条日线　日收益均值 {pct(data['mean_return'])}　日收益标准差 {pct(data['volatility'])}")
        df = pd.DataFrame(rows).rename(columns={"date": "交易日", "open": "开盘", "close": "收盘", "high": "最高", "low": "最低",
                                                "amount": "成交额（元）", "volume": "成交量（手）", "turnover": "换手率（%）", "simple_return": "简单收益"})
        st.dataframe(df.iloc[::-1], hide_index=True)
        download(df, "行情记录.csv")


def factors_page(info, day):
    names = info["factors"]
    selected = st.selectbox("查看因子", list(names), index=list(names).index("rsi_14"), format_func=names.get)
    data = api("/factors", params={"day": day, "factor": selected})
    a, b, c = st.columns(3)
    a.metric(names[selected], number(data["values"][selected], 4))
    b.metric("已就绪因子", f"{sum(v is not None for v in data['values'].values())} / {len(names)}")
    horizon = info["predict_n_days"]
    c.metric(f"{horizon} 日标签阈值", f"±{info['label_thresh']}")
    if data["factor_issue"]:
        st.info(data["factor_issue"])
    with st.container(border=True):
        st.subheader("因子走势")
        line_chart(data["history"], [("value", names[selected])], "factor_chart")
    st.subheader("滚动窗口")
    st.dataframe(pd.DataFrame(data["windows"]), hide_index=True)
    with st.expander("查看全部 19 项因子"):
        st.dataframe(pd.DataFrame([{"因子": names[k], "字段": k, "数值": v} for k, v in data["values"].items()]), hide_index=True)
    st.caption(f"标签按当日收盘到第 {horizon} 个后续交易日收盘的对数收益划分。")


def signals_page(info, day):
    result = api("/signal", params={"day": day})
    horizon = result["predict_n_days"]
    key = (info["snapshot_id"], info["model"], horizon, result["label_thresh"], day)
    with st.container(border=True):
        a, b = st.columns([3, 1])
        a.subheader(f"未来 {horizon} 个交易日的趋势判断")
        if b.button("现场调用模型", type="primary", disabled=not info["can_run_model"] or bool(result["factor_issue"])):
            with st.spinner("正在请求百炼"):
                st.session_state["last_signal"] = (key, api("/signal", "POST", json={"day": day, "live": True}))
        last_key, live = st.session_state.get("last_signal", (None, None))
        record = live if key == last_key else result["record"]
        if record:
            st.metric("模型判断", record["signal"])
            st.write(record["reason"])
            mode = "现场调用" if key == last_key else "已保存的 API 回放"
            st.caption(f"{mode} · {record['model']} · {record['recorded_at']} · 因子 " + "、".join(record["factors"]))
            if key == last_key and record.get("existing_replay"):
                st.caption("本次为现场复算。固定区间的评测和回测使用首次存档的同日信号。")
        elif not result["factor_issue"]:
            st.info("当前预测配置下，该日尚无已保存的响应。")
        if result["factor_issue"]:
            st.info(result["factor_issue"])
    with st.expander("模型输入与事后核对"):
        st.json(result["values"], expanded=False)
        if result["known_on"]:
            st.write(f"实际类别为 **{result['actual']}**，{horizon} 日对数收益为 {pct(result['future_log_return'])}，在 {result['known_on']} 收盘后可知。")
        else:
            st.write(f"快照中尚未覆盖之后的 {horizon} 个交易日。")
    ev = api("/evaluation")
    st.subheader("固定区间的历史评测")
    if ev["rows"]:
        st.caption(f"{ev['rows'][0]['date']} — {ev['rows'][-1]['date']}　基线在相同有效日期始终预测“平”。")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("有效日期", f"{ev['valid']} / {ev['total']}")
    c2.metric("API 准确率", pct(ev["model"]["accuracy"]))
    c3.metric("API Macro-F1", number(ev["model"]["macro_f1"], 3))
    c4.metric("基线准确率", pct(ev["baseline"]["accuracy"]))
    if ev["valid"] < ev["total"] and st.button("补齐未评测日期", disabled=not info["can_run_model"]):
        pending = [r["date"] for r in ev["rows"] if r["predicted"] is None]
        bar = st.progress(0)
        for i, target in enumerate(pending, 1):
            api("/signal", "POST", json={"day": target})
            bar.progress(i / len(pending))
        st.rerun()
    with st.expander("混淆矩阵与逐日结果"):
        st.caption(f"行对应实际类别，列对应预测类别。基线 Macro-F1 为 {number(ev['baseline']['macro_f1'], 3)}。")
        st.table(pd.DataFrame(ev["confusion"], index=ev["labels"], columns=ev["labels"]))
        df = pd.DataFrame(ev["rows"], columns=["date", "actual", "predicted", "future_log_return"]).rename(
            columns={"date": "日期", "actual": "实际", "predicted": "预测", "future_log_return": f"{ev['predict_n_days']} 日对数收益"})
        st.dataframe(df, hide_index=True)
        download(df, "历史评测.csv")


def backtest_page(day):
    fee = st.slider("单边模拟费用 · 基点（1 基点 = 0.01%）", 0, 100, 10)
    result = api("/backtest", params={"fee_bps": fee})
    stats = result["summary"]
    if not stats:
        st.info("快照尚无可评测区间。")
        return
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("策略净收益", pct(stats["return"]))
    c2.metric("最大回撤", pct(stats["max_drawdown"]))
    c3.metric("持有基准收益", pct(stats["benchmark_return"]))
    c4.metric("成交次数", stats["trades"])
    with st.container(border=True):
        st.subheader("策略与持有基准净值")
        line_chart(result["curve"], [("strategy", "API 信号策略"), ("benchmark", "买入并持有")], "net_chart", day)
    st.caption("初始净值 1。判涨持有，平或跌空仓，缺失信号维持原仓位。收盘信号最早于下一交易日开盘执行，期末按收盘价估值。")
    st.subheader("模拟成交明细")
    df = pd.DataFrame(result["trades"], columns=["signal_date", "executed", "side", "price", "fee"])
    focus = df[(df.signal_date == day) | (df.executed == day)]
    if not focus.empty:
        st.caption(f"所选日 {day} 对应 {len(focus)} 条信号或成交记录。")
    elif not df.empty:
        st.caption(f"所选日 {day} 没有换仓记录。")
    df = df.rename(columns={"signal_date": "信号日", "executed": "成交日", "side": "方向", "price": "开盘价", "fee": "费用（净值单位）"})
    st.dataframe(df, hide_index=True)
    download(df, "回测成交.csv")


def annual_page(info, day):
    available = api("/documents", params={"as_of": day})
    st.caption(f"查询范围为 {day} 当日及以前披露的 {len(available)} 份材料。")
    last_day, record = st.session_state.get("last_answer", (None, None))
    event = course_page(
        screen="annual", api_url=API_URL, access_token=st.session_state["access_token"],
        day=day, faq=list(FAQ), may_research=info["may_research"], configured=info["configured"],
        can_run_model=info["can_run_model"], previous=record if last_day == day else None, key=f"annual_{day}",
    )
    if event and event.get("event") == "expired":
        api("/auth/me")
    if event and event.get("event") == "report" and event.get("day") == day:
        st.session_state["last_answer"] = (day, event.get("record"))
    with st.expander("已披露的材料"):
        for doc in available:
            document_source(doc["title"], doc["url"], doc["id"], doc["title"], f"doc_{doc['id']}")
            st.caption(f"披露日 {doc['published']}　索引片段 {doc['chunks']}")


def main():
    if not st.session_state.get("access_token"):
        login_page()
        return
    user = api("/auth/me")
    pages = ["行情总览", "因子分析", "模型信号", "策略回测", "年报问答"]
    if user["role"] == "admin":
        pages.append("账号管理")
    with st.sidebar:
        st.title("A 股复盘台")
        st.caption(f"{user['username']} · {ROLE_NAMES[user['role']]}")
        if st.button("退出登录"):
            api("/auth/logout", "POST")
            st.session_state.clear()
            st.rerun()
        page = st.radio("工作区", pages)
    if page == "账号管理":
        accounts_page()
        return
    info = api("/snapshot")
    info["may_research"] = can_research(user)
    info["can_run_model"] = info["may_research"] and info["configured"]
    with st.sidebar:
        st.divider()
        st.markdown(f"**{info['name']}**　{info['symbol']}.SZ")
        default = info["eval_dates"][-1] if info["eval_dates"] else info["dates"][-1]
        day = st.selectbox("研究日期", info["dates"], index=info["dates"].index(default))
        st.caption(f"快照共 {info['rows']} 个交易日\n\n{info['dates'][0]} — {info['dates'][-1]}")
        st.caption(f"模型　{info['model']}\n\n{'后端已配置 API' if info['configured'] else '已保存结果可离线回放'}")
    st.caption(f"{info['name']}　{info['symbol']}.SZ　 /　 {day}")
    st.title(page)
    if page == "行情总览":
        quote_page(day)
    elif page == "因子分析":
        factors_page(info, day)
    elif page == "模型信号":
        signals_page(info, day)
    elif page == "策略回测":
        backtest_page(day)
    else:
        annual_page(info, day)


try:
    main()
except ApiError as error:
    st.error(str(error))
