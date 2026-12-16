"""[TV3] F5-skill: Script kiểm tra điều kiện đổi trả (thời hạn, trạng thái đơn)."""

from typing import Any


def verify_return_eligibility(order: dict[str, Any], days_limit: int = 7) -> dict[str, Any]:
    """Kiểm tra đơn hàng có đủ điều kiện đổi trả trong hạn days_limit ngày hay không."""
    return {
        "eligible": False,
        "reason": "TV3: Cần triển khai logic kiểm tra trạng thái & số ngày kể từ ngày giao.",
    }
