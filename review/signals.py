import json

from course import config
from . import auth, provider
from .market import FACTORS, date_row, factor_input
from .settings import DATA, LABELS, MODEL, PROMPT_VERSION, SYMBOL, database, utc_now

SYSTEM = """你是课堂历史回放的数值分类器。只使用给定的当日量价因子，不查询外部信息。
预测此后 {days} 个交易日的对数收益类别。大于{threshold}为涨，小于-{threshold}为跌，其余为平。
综合考虑趋势、波动与量能。只输出 JSON 对象，signal 取涨、平、跌之一，reason 是不超过80字的中文理由，
factors 是理由实际使用的原始因子键名数组，键名逐字取自输入 values。不要给出具体收益预测、买卖指令或虚构信息。"""


def prompt_version():
    # v1 历史记录未单独存储周期和阈值；这个旧键专属于当时的五日、±0.02 口径。
    if (config.PREDICT_N_DAYS, config.LABEL_THRESH) == (5, 0.02):
        return PROMPT_VERSION
    return f"{PROMPT_VERSION}:days={config.PREDICT_N_DAYS}:threshold={float(config.LABEL_THRESH)}"


def save(record):
    key = (record["snapshot_id"], record["symbol"], record["date"], record["model"], record["prompt_version"])
    with database() as conn:
        conn.execute("INSERT OR IGNORE INTO signal VALUES (?,?,?,?,?,?)",
                     (*key, json.dumps(record, ensure_ascii=False)))


def initialize():
    with database() as conn:
        conn.execute("""CREATE TABLE IF NOT EXISTS signal(
            snapshot TEXT, symbol TEXT, day TEXT, model TEXT, prompt TEXT, result TEXT NOT NULL,
            PRIMARY KEY(snapshot,symbol,day,model,prompt))""")
    bundled = DATA / "demo" / "signals.json"
    if bundled.is_file():
        for record in json.loads(bundled.read_text(encoding="utf-8")):
            save(record)


def recorded(snapshot_id):
    with database() as conn:
        rows = conn.execute("SELECT day,result FROM signal WHERE snapshot=? AND symbol=? AND model=? AND prompt=?",
                            (snapshot_id, SYMBOL, MODEL, prompt_version())).fetchall()
    return {r["day"]: json.loads(r["result"]) for r in rows}


def predict(snapshot_id, frame, day, live=False, *, allow_generation=True):
    if live:
        auth.require_research(allow_generation)
    row = date_row(frame, day)
    day = row.trade_date.date().isoformat()
    values = factor_input(row, trading_days=frame.index.get_loc(row.trade_date) + 1)
    previous = recorded(snapshot_id).get(day)
    if previous and not live:
        return {**previous, "mode": "replay"}
    auth.require_research(allow_generation)
    # 日期、股票代码、事后收益和标签均不进入提示词。
    version = prompt_version()
    system = SYSTEM.format(days=config.PREDICT_N_DAYS, threshold=config.LABEL_THRESH)
    result = provider.generate_json(system, json.dumps(
        {"definitions": FACTORS, "values": values}, ensure_ascii=False, allow_nan=False))
    signal = result.get("signal")
    reason = result.get("reason")
    factors = result.get("factors")
    if (signal not in LABELS or not isinstance(reason, str) or not reason.strip()
            or not isinstance(factors, list) or not 1 <= len(factors) <= len(FACTORS)
            or not all(isinstance(f, str) and f in FACTORS for f in factors)):
        raise provider.ModelError("模型返回的类别、说明或因子标识无效。该次结果未纳入评测。")
    record = {"date": day, "symbol": SYMBOL, "snapshot_id": snapshot_id, "model": MODEL,
              "prompt_version": version, "signal": signal, "reason": reason.strip(),
              "factors": list(dict.fromkeys(factors)), "recorded_at": utc_now()}
    save(record)
    return {**record, "mode": "live", "existing_replay": previous is not None}
