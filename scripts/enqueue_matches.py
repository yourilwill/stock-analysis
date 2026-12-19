#!/usr/bin/env python3
"""tdnet_earnings_check.py --json の出力(標準入力経由)を受け取り、
analyzed_matches(分析済み銘柄)を夜間バッチの積み残しキュー(analysis_results/queue_state.json)へ
追記するCLIツール。held_matches(保有のみで未分析)は対象外
(docs/design_doc/stock-analysis/nightly-batch.md参照)。

キューは1銘柄1項目で持つ(run_queued_analysis.pyが証券コードで項目を引くため)。
同じ銘柄が既にキューにある場合:
- pending / in_progress: まだ処理されていないので何もしない。
- done / failed_needs_attention: 前回とは別の決算発表なので、決算区分と検知日を
  新しくしてpendingに戻す。ただし検知日が同じなら同じ発表なので戻さない
  (同じ日に通知を流し直したときに二重に分析しないため)。

使い方:
    python3 tdnet_earnings_check.py <date> --json | python3 enqueue_matches.py
"""
import json
import sys
from pathlib import Path

QUEUE_STATE_PATH = Path(__file__).resolve().parent.parent / "analysis_results" / "queue_state.json"


def load_queue_state() -> list:
    if not QUEUE_STATE_PATH.exists():
        return []
    return json.loads(QUEUE_STATE_PATH.read_text(encoding="utf-8"))


def save_queue_state(queue: list) -> None:
    QUEUE_STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = QUEUE_STATE_PATH.with_suffix(".json.tmp")
    tmp_path.write_text(json.dumps(queue, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp_path.replace(QUEUE_STATE_PATH)


def main():
    try:
        payload = json.load(sys.stdin)
    except json.JSONDecodeError as e:
        print(f"エラー: 標準入力がJSONとして読み取れませんでした: {e}", file=sys.stderr)
        sys.exit(1)

    detected_date = payload.get("date")
    analyzed_matches = payload.get("analyzed_matches")
    if not detected_date or analyzed_matches is None:
        print("エラー: 標準入力のJSONに date / analyzed_matches フィールドがありません", file=sys.stderr)
        sys.exit(1)

    queue = load_queue_state()
    items_by_code = {item["code"]: item for item in queue}

    added = []
    requeued = []
    for match in analyzed_matches:
        code = match["code"]
        item = items_by_code.get(code)
        if item is None:
            item = {
                "code": code,
                "name": match["name"],
                "kubun": match["kubun"],
                "detected_date": detected_date,
                "status": "pending",
                "attempts": 0,
            }
            queue.append(item)
            items_by_code[code] = item
            added.append(code)
        elif item["status"] in ("done", "failed_needs_attention") and item["detected_date"] != detected_date:
            # 前回の決算(例: 第3四半期)を処理済みの銘柄に、次の決算(例: 本決算)が来たケース。
            # 前回の処理結果(processed_date/summary)は消す。残すとqueue_status.pyが
            # 「前回バッチの処理結果」として古い内容を報告してしまうことがあるため。
            item.update({
                "name": match["name"],
                "kubun": match["kubun"],
                "detected_date": detected_date,
                "status": "pending",
                "attempts": 0,
            })
            item.pop("processed_date", None)
            item.pop("summary", None)
            requeued.append(code)

    save_queue_state(queue)
    print(
        f"{len(added)}件をキューに追加、{len(requeued)}件を再投入しました(検知日: {detected_date})。"
        + (f" 追加: {', '.join(added)}" if added else "")
        + (f" 再投入: {', '.join(requeued)}" if requeued else "")
    )


if __name__ == "__main__":
    main()
