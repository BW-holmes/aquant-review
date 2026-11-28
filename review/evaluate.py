"""运行固定历史区间的 API 评测，单日失败可原地续跑。"""
import argparse
import json
from concurrent.futures import ThreadPoolExecutor, as_completed

from . import signals
from .market import assessment, snapshot
from .provider import ModelError
from .research import evaluate
from .settings import DATA


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fill", action="store_true", help="对缺失的评测日实际调用百炼")
    parser.add_argument("--export-demo", action="store_true", help="导出本次评测窗口的已保存真实响应")
    args = parser.parse_args()
    signals.initialize()
    sid, frame = snapshot()
    dates = [d.date().isoformat() for d in assessment(frame).index]
    records = signals.recorded(sid)
    missing = [d for d in dates if d not in records]
    if args.fill and missing:
        # 先验证认证和输出格式，避免配置错误时重复请求整批数据。
        try:
            signals.predict(sid, frame, missing[0])
        except ModelError as exc:
            parser.exit(2, f"首个交易日调用失败：{exc}\n")
        with ThreadPoolExecutor(max_workers=3) as pool:
            pending = {pool.submit(signals.predict, sid, frame, d): d for d in missing[1:]}
            for future in as_completed(pending):
                try:
                    future.result()
                except ModelError as exc:
                    print(f"{pending[future]} 调用失败：{exc}", flush=True)
    records = signals.recorded(sid)
    result = evaluate(frame, records)
    print(json.dumps({k: v for k, v in result.items() if k != "rows"}, ensure_ascii=False))
    if args.export_demo:
        if not any(d in records for d in dates):
            parser.exit(2, "没有可导出的真实响应。\n")
        path = DATA / "demo" / "signals.json"
        path.write_text(json.dumps([records[d] for d in dates if d in records], ensure_ascii=False, indent=2)
                        + "\n", encoding="utf-8")
    if args.fill and result["valid"] != result["total"]:
        parser.exit(2, "部分日期仍缺少结果，可再次运行 --fill。\n")


if __name__ == "__main__":
    main()
