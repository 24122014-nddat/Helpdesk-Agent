"""[TV1] F3: Quản lý memory nhiều lượt (compaction) và lưu fact đa phiên (source, date)."""

import json
import re
from datetime import date as dt_date
from pathlib import Path
from typing import Any, Optional

from src.contracts import DATA_DIR, MemoryFact, ToolResult
from src.llm_client import estimate_tokens

DEFAULT_MEMORY_PATH = DATA_DIR / "memory.json"
_ORDER_ID_RE = re.compile(r"\b[A-Z]{2}\d{3,6}\b")
_SIZE_RE = re.compile(r"\b(?:size|cỡ)\s*(xs|s|m|l|xl|xxl)\b", re.IGNORECASE)
_PHONE_RE = re.compile(r"(?<!\d)(?:0\d{9}|\+84\d{9})(?!\d)")


class CustomerMemory:
    """Bộ nhớ dài hạn lưu ngoài model (JSON), tách theo customer_id kèm source và date."""

    def __init__(self, path: Path = DEFAULT_MEMORY_PATH) -> None:
        self.path = Path(path)
        self.store: dict[str, dict[str, MemoryFact]] = self._read()

    def _read(self) -> dict[str, dict[str, MemoryFact]]:
        if not self.path.exists():
            return {}
        raw = self.path.read_text(encoding="utf-8").strip()
        if not raw:
            return {}
        data = json.loads(raw)
        return data if isinstance(data, dict) else {}

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(
            json.dumps(self.store, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )

    def remember(
        self,
        customer_id: str,
        key: str,
        fact: str,
        source: str,
        fact_date: Optional[str] = None,
    ) -> tuple[str, MemoryFact]:
        """Ghi hoặc cập nhật fact mới nhất (fact mới ghi đè fact cũ cùng key)."""
        cid = customer_id.strip()
        if not cid:
            raise ValueError("customer_id không được rỗng")
        customer_facts = self.store.setdefault(cid, {})
        existed = key in customer_facts
        entry: MemoryFact = {
            "fact": fact.strip(),
            "source": source.strip(),
            "date": (fact_date or str(dt_date.today())).strip(),
        }
        customer_facts[key] = entry
        self._save()
        return ("updated" if existed else "added"), entry

    def forget(self, customer_id: str, key: str) -> bool:
        """Xóa một fact ngắn hạn không cần giữ lâu."""
        customer_facts = self.store.get(customer_id.strip())
        if not customer_facts or key not in customer_facts:
            return False
        customer_facts.pop(key)
        self._save()
        return True

    def load(
        self,
        customer_id: str,
        keys: Optional[list[str]] = None,
    ) -> list[MemoryFact]:
        """Trả về danh sách fact đã lưu cho khách hàng."""
        customer_facts = self.store.get(customer_id.strip(), {})
        if keys is None:
            return list(customer_facts.values())
        return [customer_facts[k] for k in keys if k in customer_facts]

    def load_items(
        self,
        customer_id: str,
        keys: Optional[list[str]] = None,
    ) -> dict[str, MemoryFact]:
        """Trả về dict {key: MemoryFact} phục vụ hiển thị/kiểm tra."""
        customer_facts = self.store.get(customer_id.strip(), {})
        if keys is None:
            return dict(customer_facts)
        return {k: customer_facts[k] for k in keys if k in customer_facts}

    def format_for_prompt(
        self,
        customer_id: str,
        keys: Optional[list[str]] = None,
    ) -> str:
        """Định dạng các fact thành đoạn ngắn gọn để nạp vào context phiên mới."""
        items = self.load_items(customer_id, keys=keys)
        if not items:
            return ""
        lines = [
            f"- {k}: {v['fact']} (nguồn: {v['source']}, ngày: {v['date']})"
            for k, v in items.items()
        ]
        return "\n".join(lines)


def load_customer_facts(
    customer_id: str,
    path: Path = DEFAULT_MEMORY_PATH,
) -> list[MemoryFact]:
    """Nạp các fact đã lưu từ phiên trước của khách hàng (mỗi fact có source, date)."""
    if not customer_id or not customer_id.strip():
        return []
    return CustomerMemory(path=path).load(customer_id)


def save_customer_fact(
    customer_id: str,
    fact: str,
    source: str,
    date: str,
    key: Optional[str] = None,
    path: Path = DEFAULT_MEMORY_PATH,
) -> ToolResult:
    """Lưu fact mới của khách hàng vào data/memory.json kèm nguồn và ngày."""
    if not customer_id or not customer_id.strip():
        return {
            "ok": False,
            "error": "Thiếu customer_id để lưu memory fact.",
            "hint": "Cần cung cấp mã khách hàng hợp lệ (vd: KH001).",
        }
    if not fact or not fact.strip() or not source or not source.strip():
        return {
            "ok": False,
            "error": "Thiếu nội dung fact hoặc source.",
            "hint": "Mỗi fact bắt buộc phải có nội dung, source và date.",
        }
    resolved_key = (key or "").strip() or f"note_{abs(hash(fact.strip())) % 10000}"
    action, entry = CustomerMemory(path=path).remember(
        customer_id=customer_id,
        key=resolved_key,
        fact=fact,
        source=source,
        fact_date=date,
    )
    return {"ok": True, "data": {"action": action, "key": resolved_key, "entry": entry}}


def extract_facts_from_message(user_message: str) -> list[tuple[str, str]]:
    """Trích xuất tự động các fact bền vững phổ biến (size, khung giờ giao, SĐT)."""
    extracted: list[tuple[str, str]] = []

    size_match = _SIZE_RE.search(user_message)
    if size_match:
        size_val = size_match.group(1).upper()
        extracted.append(("clothing_size", f"Khách thường mặc size {size_val}"))

    lowered = user_message.lower()
    if "giờ hành chính" in lowered:
        extracted.append(("delivery_preference", "Ưu tiên nhận hàng giờ hành chính"))
    elif "buổi tối" in lowered or "ngoài giờ" in lowered:
        extracted.append(("delivery_preference", "Ưu tiên nhận hàng buổi tối / ngoài giờ"))
    elif "cuối tuần" in lowered:
        extracted.append(("delivery_preference", "Ưu tiên nhận hàng cuối tuần"))

    phone_match = _PHONE_RE.search(re.sub(r"[\s\-.]+", "", user_message))
    if phone_match:
        phone = phone_match.group(0)
        if phone.startswith("+84"):
            phone = "0" + phone[3:]
        extracted.append(("phone", f"Số điện thoại liên hệ: {phone}"))

    return extracted


def compact_history(
    messages: list[dict[str, Any]],
    token_budget: int = 2000,
    keep_last_messages: int = 8,
) -> list[dict[str, Any]]:
    """Nén các lượt hội thoại cũ thành 1 checkpoint có cấu trúc khi vượt ngân sách token."""
    if not messages or len(messages) <= keep_last_messages:
        return list(messages)

    total_tokens = sum(
        estimate_tokens(str(m.get("content") or "")) for m in messages
    )
    if total_tokens <= token_budget:
        return list(messages)

    old = messages[:-keep_last_messages]
    recent = messages[-keep_last_messages:]

    orders_discussed = sorted(
        {
            match
            for m in old
            for match in _ORDER_ID_RE.findall(str(m.get("content") or "").upper())
        }
    )
    user_snippets = [
        str(m.get("content") or "").strip()[:80]
        for m in old
        if m.get("role") == "user" and m.get("content")
    ]
    checkpoint = {
        "role": "system",
        "content": json.dumps(
            {
                "checkpoint": True,
                "summarized_messages": len(old),
                "orders_discussed": orders_discussed,
                "previous_topics": user_snippets[-3:],
            },
            ensure_ascii=False,
        ),
    }
    return [checkpoint] + list(recent)


class SessionStore:
    """Lưu trữ lịch sử hội thoại trong phiên theo session_id."""

    def __init__(self) -> None:
        self._sessions: dict[str, list[dict[str, Any]]] = {}

    def get(self, session_id: str) -> list[dict[str, Any]]:
        return list(self._sessions.get(session_id, []))

    def set(self, session_id: str, history: list[dict[str, Any]]) -> None:
        self._sessions[session_id] = list(history)

    def append_turn(
        self,
        session_id: str,
        user_message: str,
        assistant_answer: str,
    ) -> None:
        history = self._sessions.setdefault(session_id, [])
        history.append({"role": "user", "content": user_message})
        history.append({"role": "assistant", "content": assistant_answer})

    def clear(self, session_id: str) -> None:
        self._sessions.pop(session_id, None)
