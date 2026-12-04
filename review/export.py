"""导出当前快照的历史评测、模拟净值和成交。"""
import argparse
import csv
import json
from pathlib import Path

from . import service, signals
from .market import snapshot
from .research import backtest, evaluate
from .settings import MODEL, RUNTIME, SYMBOL


def write_csv(path, fields, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def export(folder, fee_bps=10):
    service.initialize()
    snapshot_id, frame = snapshot()
    records = signals.recorded(snapshot_id)
    evaluation = evaluate(frame, records)
    simulation = backtest(frame, records, fee_bps)
    rows, curve = evaluation["rows"], simulation["curve"]
    summary = {
        "symbol": SYMBOL, "snapshot_sha256": snapshot_id, "trading_days": len(frame), "model": MODEL,
        "prompt_version": signals.prompt_version(), "execution": "next_trading_open", "fee_bps_per_side": fee_bps,
        "predict_n_days": evaluation["predict_n_days"], "label_thresh": evaluation["label_thresh"],
        "signal_window": [rows[0]["date"], rows[-1]["date"]] if rows else [],
        "valuation_window": [curve[0]["date"], curve[-1]["date"]] if curve else [],
        "evaluation": {key: value for key, value in evaluation.items() if key not in ("rows", "predict_n_days", "label_thresh")},
        "backtest": simulation["summary"],
    }
    folder.mkdir(parents=True, exist_ok=True)
    return_field = "five_day_return" if evaluation["predict_n_days"] == 5 else "future_log_return"
    fields = ["date", "actual", "predicted", return_field]
    write_csv(folder / "evaluation.csv", fields, ({field: row[field] for field in fields} for row in rows))
    write_csv(folder / "nav.csv", ["date", "strategy", "benchmark"], curve)
    write_csv(folder / "trades.csv", ["signal_date", "executed", "side", "price", "fee"], simulation["trades"])
    (folder / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", nargs="?", type=Path, default=RUNTIME / "exports")
    parser.add_argument("--fee-bps", type=float, default=10)
    args = parser.parse_args()
    export(args.directory, args.fee_bps)
    print(f"评测、净值、成交及摘要已导出到 {args.directory}。")
