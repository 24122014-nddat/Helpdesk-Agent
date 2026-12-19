"""[TV2] Đọc/ghi các file JSON trong data/ cho Tool."""

import json
import os
import threading
import time
from pathlib import Path
from typing import Any, Callable

from src.contracts import DATA_DIR

_LOCK = threading.RLock()


def data_dir() -> Path:
    """Thư mục dữ liệu; đặt HELPDESK_DATA_DIR để test/eval chạy trên bản sao, không làm bẩn data/."""
    return Path(os.environ.get("HELPDESK_DATA_DIR") or DATA_DIR)


def _retry_locked(action: Callable[[], Any]) -> Any:
    """Windows báo PermissionError khi một tiến trình khác (vd MCP Server) đọc đúng lúc file được thay."""
    for _ in range(20):
        try:
            return action()
        except PermissionError:
            time.sleep(0.05)
    return action()


def load_rows(filename: str) -> list[dict[str, Any]]:
    with _LOCK:
        path = data_dir() / filename
        rows = json.loads(_retry_locked(lambda: path.read_text(encoding="utf-8")))
    if not isinstance(rows, list):
        raise ValueError(f"{filename} phải là một danh sách JSON")
    return rows


def update_rows(filename: str, change: Callable[[list[dict[str, Any]]], Any]) -> Any:
    """Đọc - sửa - ghi trong một khoá; chỉ ghi khi `change` thêm bản ghi vào danh sách.

    Ghi ra file tạm rồi thay thế, nên tiến trình bị ngắt giữa chừng cũng không làm hỏng file cũ.
    """
    with _LOCK:
        rows = load_rows(filename)
        before = len(rows)
        result = change(rows)
        if len(rows) != before:
            path = data_dir() / filename
            tmp = path.with_name(path.name + ".tmp")
            tmp.write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            _retry_locked(lambda: os.replace(tmp, path))
        return result


def next_id(rows: list[dict[str, Any]], key: str, prefix: str) -> str:
    """Mã tăng dần dạng TK0001, tính từ mã lớn nhất đang có."""
    used = [int(str(row[key])[len(prefix):]) for row in rows]
    return f"{prefix}{max(used, default=0) + 1:04d}"
