"""[TV4] F8: Ghi nhận mọi lượt chạy & mọi lời gọi Tool vào file JSONL trong runs/."""

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.contracts import RUNS_DIR


def log_event(
    trace_id: str,
    event_type: str,
    payload: dict[str, Any],
    log_path: Path | None = None,
) -> Path:
    """Ghi 1 dòng JSONL vào runs/audit_log.jsonl (đảm bảo không chứa API key thật)."""
    target = log_path or (RUNS_DIR / "audit_log.jsonl")
    target.parent.mkdir(parents=True, exist_ok=True)
    record = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "trace_id": trace_id,
        "event_type": event_type,
        "payload": payload,
    }
    with target.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")
    return target
