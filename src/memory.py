"""[TV1] F3: Quản lý memory nhiều lượt và lưu fact đa phiên (kèm source & date)."""

from typing import Any

from src.contracts import MemoryFact, ToolResult


def load_customer_facts(customer_id: str) -> list[MemoryFact]:
    """Nạp các fact đã lưu từ phiên trước của khách hàng (mỗi fact có source, date)."""
    return []


def save_customer_fact(
    customer_id: str,
    fact: str,
    source: str,
    date: str,
) -> ToolResult:
    """Lưu fact mới của khách hàng vào data/memory.json kèm nguồn và ngày."""
    raise NotImplementedError("TV1: Cần triển khai save_customer_fact.")


def compact_history(messages: list[dict[str, Any]], max_messages: int = 12) -> list[dict[str, Any]]:
    """Nén lịch sử hội thoại khi số lượt vượt ngưỡng để tiết kiệm context window."""
    return messages[-max_messages:]
