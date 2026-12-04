import numpy as np
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score

from course import config
from .market import assessment, rounded
from .settings import LABELS


def evaluate(frame, predictions, size=40):
    dates = assessment(frame, size)
    horizon = config.PREDICT_N_DAYS
    rows = []
    for day, row in dates.iterrows():
        date = day.date().isoformat()
        entry = predictions.get(date)
        result = {"date": date, "actual": LABELS[int(row.label)], "predicted": entry["signal"] if entry else None,
                  "future_log_return": rounded(row.future_log_ret)}
        if horizon == 5:
            result["five_day_return"] = result["future_log_return"]  # 兼容已有五日评测客户端。
        rows.append(result)
    matched = [r for r in rows if r["predicted"] is not None]
    true = [r["actual"] for r in matched]
    pred = [r["predicted"] for r in matched]

    def scores(labels):
        if not true:
            return {"accuracy": None, "macro_f1": None}
        return {"accuracy": rounded(accuracy_score(true, labels)),
                "macro_f1": rounded(f1_score(true, labels, labels=list(LABELS), average="macro", zero_division=0))}

    matrix = confusion_matrix(true, pred, labels=list(LABELS)).tolist() if true else np.zeros((3, 3), dtype=int).tolist()
    return {"predict_n_days": horizon, "label_thresh": config.LABEL_THRESH,
            "total": len(rows), "valid": len(matched), "labels": LABELS, "model": scores(pred),
            "baseline": scores(["平"] * len(true)), "confusion": matrix, "rows": rows}


def backtest(frame, predictions, fee_bps=10, size=40):
    if not np.isfinite(fee_bps) or not 0 <= fee_bps <= 100:
        raise ValueError("单边模拟费率须在 0–100 个基点之间。")
    evaluation = assessment(frame, size)
    if evaluation.empty:
        return {"curve": [], "trades": [], "summary": {}, "fee_bps": fee_bps, "covered": 0}
    last = frame.index.get_loc(evaluation.index[-1])
    prices = frame.loc[evaluation.index[0]:frame.index[min(last + 1, len(frame) - 1)]]
    fee = fee_bps / 10000
    cash, shares = 1.0, 0.0
    baseline_shares, previous = 0.0, None
    trades, curve = [], []
    covered = sum(day.date().isoformat() in predictions for day in evaluation.index)
    signal_days = set(evaluation.index)
    for day, row in prices.iterrows():
        day_text = day.date().isoformat()
        if previous is not None:
            if not baseline_shares:
                baseline_shares = 1 / (row.open * (1 + fee))
            old_day = previous.date().isoformat()
            instruction = predictions.get(old_day) if previous in signal_days else None
            if instruction is not None:
                hold = instruction["signal"] == "涨"
                if hold and shares == 0:
                    shares = cash / (row.open * (1 + fee))
                    cost = shares * row.open * fee
                    cash = 0.0
                    trades.append({"signal_date": old_day, "executed": day_text, "side": "买入",
                                   "price": rounded(row.open), "fee": rounded(cost)})
                elif not hold and shares > 0:
                    cost = shares * row.open * fee
                    cash = shares * row.open - cost
                    shares = 0.0
                    trades.append({"signal_date": old_day, "executed": day_text, "side": "卖出",
                                   "price": rounded(row.open), "fee": rounded(cost)})
        curve.append({"date": day_text, "strategy": cash + shares * row.close,
                      "benchmark": baseline_shares * row.close if baseline_shares else 1.0})
        previous = day
    nav = np.asarray([r["strategy"] for r in curve])
    drawdown = 1 - nav / np.maximum.accumulate(nav)
    summary = {"return": rounded(nav[-1] - 1) if covered else None,
               "max_drawdown": rounded(drawdown.max()) if covered else None,
               "benchmark_return": rounded(curve[-1]["benchmark"] - 1), "trades": len(trades)}
    for r in curve:
        r["strategy"] = rounded(r["strategy"]) if covered else None
        r["benchmark"] = rounded(r["benchmark"])
    return {"curve": curve, "trades": trades, "summary": summary, "fee_bps": fee_bps, "covered": covered}
