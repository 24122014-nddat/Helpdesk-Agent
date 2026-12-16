"""[TV2] Tool ghi hoàn tiền / đổi trả vào data/refunds.json (Mức 3 - bắt buộc duyệt)."""

from src.contracts import ToolResult


def execute_refund_or_return(
    order_id: str,
    action: str,
    reason: str,
    amount_vnd: int,
) -> ToolResult:
    """Thực thi ghi giao dịch hoàn tiền/đổi trả giả lập sau khi đã qua interrupt() duyệt."""
    return {
        "ok": False,
        "error": "Chưa triển khai execute_refund_or_return.",
        "hint": "TV2: Chỉ gọi hàm này sau bước duyệt trong src/workflow/refund_workflow.py.",
    }
