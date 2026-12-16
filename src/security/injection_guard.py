"""[TV4] F8: Bộ lọc phát hiện & chặn Prompt Injection (tham khảo s5_03)."""

from src.contracts import GuardDecision


def check_injection(user_message: str) -> GuardDecision:
    """Kiểm tra tin nhắn đầu vào có dấu hiệu Prompt Injection hay không."""
    return {
        "allowed": True,
        "reason": "Stub guard: chưa kích hoạt bộ quy tắc chặn Injection.",
        "risk_type": None,
    }
