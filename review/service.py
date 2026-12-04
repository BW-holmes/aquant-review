import os

import pandas as pd

from course import config
from . import auth, knowledge, signals
from .market import FACTORS, assessment, date_row, factor_issue, rounded, snapshot, windows
from .research import backtest, evaluate
from .settings import LABELS, MODEL, STOCK_NAME, SYMBOL


def initialize():
    auth.initialize()
    signals.initialize()
    knowledge.initialize()


def overview():
    sid, df = snapshot()
    dates = [d.date().isoformat() for d in df.index]
    eval_dates = [d.date().isoformat() for d in assessment(df).index]
    return {"symbol": SYMBOL, "name": STOCK_NAME, "snapshot_id": sid, "dates": dates, "eval_dates": eval_dates,
            "rows": len(dates), "model": MODEL, "configured": bool(os.getenv("DASHSCOPE_API_KEY")),
            "predict_n_days": config.PREDICT_N_DAYS, "label_thresh": config.LABEL_THRESH,
            "factors": FACTORS, "cached_days": len(signals.recorded(sid))}


def market_history(day):
    _, df = snapshot()
    date_row(df, day)
    section = df.loc[:pd.Timestamp(day)]
    fields = ["open", "high", "low", "close", "volume", "amount", "turnover", "simple_return"]
    rows = [{"date": row.trade_date.date().isoformat(), **{f: rounded(row[f]) for f in fields}}
            for _, row in section.iterrows()]
    returns = section.simple_return.dropna()
    return {"rows": rows, "mean_return": rounded(returns.mean()), "volatility": rounded(returns.std())}


def factors(day, factor="rsi_14"):
    _, df = snapshot()
    row = date_row(df, day)
    rolling = windows(df, day, factor)
    history = df.loc[:pd.Timestamp(day), factor].tail(60)
    return {"values": {k: rounded(row[k]) for k in FACTORS}, "windows": rolling,
            "factor_issue": factor_issue(row, df.index.get_loc(row.trade_date) + 1),
            "history": [{"date": d.date().isoformat(), "value": rounded(v)} for d, v in history.items()]}


def signal(day, live=False, *, allow_generation=True):
    sid, df = snapshot()
    return signals.predict(sid, df, day, live, allow_generation=allow_generation)


def signal_view(day):
    sid, df = snapshot()
    row = date_row(df, day)
    known_on = row.label_known_on
    return {"record": signals.recorded(sid).get(row.trade_date.date().isoformat()),
            "values": {k: rounded(row[k]) for k in FACTORS},
            "factor_issue": factor_issue(row, df.index.get_loc(row.trade_date) + 1),
            "actual": None if pd.isna(row.label) else LABELS[int(row.label)],
            "future_log_return": rounded(row.future_log_ret),
            "known_on": None if pd.isna(known_on) else known_on.date().isoformat(),
            "predict_n_days": config.PREDICT_N_DAYS, "label_thresh": config.LABEL_THRESH}


def assessment_result():
    sid, df = snapshot()
    return evaluate(df, signals.recorded(sid))


def simulation(fee_bps=10):
    sid, df = snapshot()
    return backtest(df, signals.recorded(sid), fee_bps)
