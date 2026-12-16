"""[TV4] F7: LangGraph workflow dùng interrupt() + checkpointer trước khi ghi hoàn tiền."""

from typing import Any, Optional


def run_refund_approval(
    thread_id: str,
    order_id: str,
    action: str,
    reason: str,
    amount_vnd: int,
    approve_decision: Optional[bool] = None,
) -> dict[str, Any]:
    """Chạy hoặc resume workflow hoàn tiền/đổi trả có interrupt() trước bước ghi.

    - Lần gọi đầu (approve_decision=None): tạm dừng tại interrupt() và trả yêu cầu duyệt.
    - Khi resume (approve_decision=True): gọi execute_refund_or_return ghi vào data/refunds.json.
    - Khi resume (approve_decision=False): từ chối, tuyệt đối không ghi dữ liệu.
    """
    raise NotImplementedError(
        "TV4: Cần triển khai LangGraph StateGraph + interrupt() + checkpointer (theo s5_01)."
    )
