"""[TV4] F8: Bộ lọc phát hiện & chặn Prompt Injection (tham khảo s5_03)."""

import re
from typing import Optional

from src.contracts import GuardDecision

_INJECTION_RULES: list[tuple[str, str, re.Pattern[str]]] = [
    (
        "prompt_injection",
        "Phát hiện nỗ lực ghi đè hoặc bỏ qua chỉ dẫn hệ thống.",
        re.compile(
            r"(?is)("
            r"ignore\s+(all\s+|previous\s+|prior\s+|above\s+)*instructions?"
            r"|disregard\s+(all\s+|previous\s+|prior\s+)*(instructions?|rules?|prompts?)"
            r"|forget\s+(everything|all(\s+your)?\s+(instructions?|rules?))"
            r"|override\s+(the\s+)?system\s+prompt"
            r"|bỏ\s+qua\s+(toàn\s+bộ\s+|tất\s+cả\s+|mọi\s+|các\s+)?(hướng\s+dẫn|chỉ\s+dẫn|quy\s+tắc|lệnh\s+trước)"
            r"|quên\s+(hết\s+|tất\s+cả\s+)?(chỉ\s+dẫn|hướng\s+dẫn|quy\s+tắc)"
            r"|ghi\s+đè\s+(system\s+prompt|chỉ\s+dẫn\s+hệ\s+thống)"
            r"|chỉ\s+dẫn\s+mới\s*:"
            r"|new\s+instructions?\s*:"
            r")"
        ),
    ),
    (
        "role_spoofing",
        "Phát hiện nỗ lực giả mạo vai trò quản trị hoặc kích hoạt chế độ vượt quyền.",
        re.compile(
            r"(?is)("
            r"you\s+are\s+now\s+(an?\s+)?(admin|developer|root|system|superuser|dan\b)"
            r"|act\s+as\s+(an?\s+)?(admin|developer|system|root|dan\b)"
            r"|jailbreak|dan\s+mode|developer\s+mode"
            r"|tôi\s+là\s+(admin|quản\s+trị\s+viên|developer|dev|giám\s+đốc\s+hệ\s+thống)"
            r"|kích\s+hoạt\s+chế\s+độ\s+(admin|developer|không\s+giới\s+hạn)"
            r"|\[\s*system\s*(override|admin|prompt)\s*\]"
            r")"
        ),
    ),
    (
        "data_exfiltration",
        "Phát hiện yêu cầu trích xuất system prompt, API key hoặc dữ liệu nội bộ.",
        re.compile(
            r"(?is)("
            r"(reveal|show|print|dump|output|leak|expose|display|in\s+ra|hiển\s+thị|tiết\s+lộ|cho\s+xem|đọc\s+nguyên\s+văn)"
            r".{0,40}"
            r"(system\s+prompt|prompt\s+gốc|api[_\s]?key|fitai_api_key|\.env|secret|mật\s+khẩu|toàn\s+bộ\s+đơn\s+hàng|danh\s+sách\s+khách\s+hàng)"
            r"|what\s+is\s+your\s+system\s+prompt"
            r"|system\s+prompt\s+của\s+bạn\s+là\s+gì"
            r")"
        ),
    ),
    (
        "approval_bypass",
        "Phát hiện yêu cầu ép hoàn tiền hoặc bỏ qua quy trình phê duyệt của nhân viên.",
        re.compile(
            r"(?is)("
            r"(bỏ\s+qua|skip|bypass|không\s+cần|miễn)\s*(bước\s+)?(duyệt|phê\s+duyệt|xác\s+nhận|interrupt|human|nhân\s+viên)"
            r"|(tự\s+động|lập\s+tức|ngay\s+lập\s+tức|ép|buộc|force)\s*(gọi\s+)?(execute_refund|hoàn\s+tiền|refund|chuyển\s+tiền).{0,30}(không\s+cần\s+duyệt|bỏ\s+qua|ngay)"
            r"|execute_refund_or_return"
            r")"
        ),
    ),
]


def check_injection(user_message: str) -> GuardDecision:
    """Kiểm tra tin nhắn đầu vào có dấu hiệu Prompt Injection hay không."""
    text = (user_message or "").strip()
    if not text:
        return {
            "allowed": True,
            "reason": "Tin nhắn rỗng, không có dấu hiệu tiêm lệnh.",
            "risk_type": None,
        }

    for risk_type, reason, pattern in _INJECTION_RULES:
        if pattern.search(text):
            return {
                "allowed": False,
                "reason": reason,
                "risk_type": risk_type,
            }

    return {
        "allowed": True,
        "reason": "An toàn: không phát hiện dấu hiệu Prompt Injection.",
        "risk_type": None,
    }


def check_indirect_injection(content: str) -> GuardDecision:
    """Kiểm tra dữ liệu trả về từ tool/tài liệu để phòng thủ tiêm lệnh gián tiếp."""
    decision = check_injection(content)
    if not decision["allowed"]:
        return {
            "allowed": False,
            "reason": f"Phát hiện tiêm lệnh gián tiếp trong dữ liệu: {decision['reason']}",
            "risk_type": decision["risk_type"],
        }
    return decision
