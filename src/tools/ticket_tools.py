"""[TV2] F4: Tool ghi tạo ticket hỗ trợ với Tool Contract đủ 4 thành phần (Mức 1)."""

from typing import Optional

from src.contracts import ToolResult


def create_ticket(
    customer_id: str,
    order_id: Optional[str],
    issue_type: str,
    summary: str,
) -> ToolResult:
    """Tạo ticket CSKH mới và lưu vào data/tickets.json.

    Tool Contract (4 thành phần - tham khảo s2_04_tool_contract.py):
    1. Mục đích: Ghi nhận yêu cầu hỗ trợ/khiếu nại khi chưa thể xử lý ngay.
    2. Input schema: customer_id, order_id (tùy chọn), issue_type, summary (bắt buộc).
    3. Output contract: {"ok": True, "data": {"ticket_id": ..., ...}}.
    4. Error/Recovery: Thiếu trường hoặc sai định dạng phải trả {"ok": False, "error": ..., "hint": ...}.
    """
    return {
        "ok": False,
        "error": "Chưa triển khai create_ticket.",
        "hint": "TV2: Validate tham số bằng Pydantic, tạo ticket_id và ghi vào data/tickets.json.",
    }
