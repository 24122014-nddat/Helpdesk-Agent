"""[TV4] F8: Ghi nhận mọi lượt chạy & mọi lời gọi Tool vào file JSONL trong runs/."""

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.contracts import RUNS_DIR
from src.llm_client import redact_secrets

_SENSITIVE_KEYS = frozenset({"api_key", "fitai_api_key", "secret", "password", "token", "authorization"})


def _sanitize_payload(value: Any) -> Any:
    """Ẩn các trường nhạy cảm theo tên khóa và mẫu token trước khi ghi JSONL."""
    redacted = redact_secrets(value)
    if isinstance(redacted, dict):
        sanitized: dict[str, Any] = {}
        for k, v in redacted.items():
            if str(k).strip().lower() in _SENSITIVE_KEYS:
                sanitized[k] = "***REDACTED***"
            else:
                sanitized[k] = _sanitize_payload(v)
        return sanitized
    if isinstance(redacted, list):
        return [_sanitize_payload(item) for item in redacted]
    return redacted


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
        "payload": _sanitize_payload(payload),
    }
    with target.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")
    return target


def read_audit_logs(
    log_path: Path | None = None,
    trace_id: str | None = None,
) -> list[dict[str, Any]]:
    """Đọc danh sách bản ghi audit từ file JSONL (có thể lọc theo trace_id)."""
    target = log_path or (RUNS_DIR / "audit_log.jsonl")
    if not target.is_file():
        return []
    records: list[dict[str, Any]] = []
    with target.open("r", encoding="utf-8") as fh:
        for line in fh:
            raw = line.strip()
            if not raw:
                continue
            item = json.loads(raw)
            if trace_id is None or item.get("trace_id") == trace_id:
                records.append(item)
    return records
