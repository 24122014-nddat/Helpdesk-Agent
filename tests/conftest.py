"""Fixture dùng chung cho các test TV2."""

import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.contracts import DATA_DIR  # noqa: E402


@pytest.fixture
def data(tmp_path, monkeypatch):
    """Bản sao data/ với sổ ticket và hoàn tiền rỗng, để test không làm bẩn dữ liệu thật."""
    for name in ("orders.json", "inventory.json"):
        shutil.copy(DATA_DIR / name, tmp_path / name)
    for name in ("tickets.json", "refunds.json"):
        (tmp_path / name).write_text("[]", encoding="utf-8")
    monkeypatch.setenv("HELPDESK_DATA_DIR", str(tmp_path))
    return tmp_path
