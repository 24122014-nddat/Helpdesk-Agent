"""[TV1] F2-loop & Điểm tích hợp chính run_agent() cho CLI và Eval."""

from typing import Optional

from src.contracts import AgentResponse


def run_agent(
    message: str,
    session_id: str,
    customer_id: Optional[str] = None,
    approval_decision: Optional[bool] = None,
) -> AgentResponse:
    """Chạy Helpdesk Agent cho 1 lượt tin nhắn (hoặc resume khi nhân viên duyệt)."""
    raise NotImplementedError(
        "TV1: Cần triển khai vòng lặp Agent (budget, loop detector) và ghép các module."
    )
