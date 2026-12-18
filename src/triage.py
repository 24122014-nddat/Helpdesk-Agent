"""[TV1] F1: Phân loại ý định khách hàng qua Pydantic + retry tối đa 2 lần."""

import json
from typing import Any, Callable, Optional

from pydantic import ValidationError

from src.llm_client import chat
from src.schemas import IntentClassification

TRIAGE_SYSTEM_PROMPT = """Bạn là bộ phân loại ý định tin nhắn CSKH cho shop thời trang Sợi Việt Studio.
Hãy phân loại tin nhắn khách hàng vào đúng 1 trong các `intent` sau:
- track_order: hỏi trạng thái giao hàng, vị trí, tiến độ đơn hàng.
- check_inventory: hỏi sản phẩm còn hàng hay hết, còn size/màu nào, giá sản phẩm.
- policy_question: hỏi chính sách đổi trả, hoàn tiền, bảng size, phí giao hàng, bảo quản vải, ưu đãi, FAQ.
- return_refund: yêu cầu đổi size, đổi mẫu, trả hàng hoặc hoàn tiền cho một đơn hàng cụ thể.
- complaint_ticket: khiếu nại dịch vụ, giao sai/thiếu/hư hỏng, cần tạo ticket hỗ trợ nhân viên.
- other: lời chào hoặc nội dung ngoài các nhóm trên.

Quy tắc bắt buộc:
- Chỉ trả về JSON hợp lệ theo schema đã cung cấp, không thêm lời giải thích.
- Không tự bịa `order_id` hoặc `phone` nếu khách hàng không nêu (để null)."""


def parse_intent_response(raw_text: str) -> IntentClassification:
    """Tách đoạn JSON từ phản hồi của model và kiểm chứng bằng Pydantic."""
    start, end = raw_text.find("{"), raw_text.rfind("}")
    if start == -1 or end == -1 or end < start:
        raise ValueError("Không tìm thấy đối tượng JSON trong phản hồi của model")
    payload = json.loads(raw_text[start : end + 1])
    return IntentClassification.model_validate(payload)


def validate_intent_response(
    raw_text: str,
) -> tuple[Optional[IntentClassification], Optional[str]]:
    """Trả về (IntentClassification, None) nếu hợp lệ, ngược lại (None, lỗi ngắn gọn)."""
    try:
        return parse_intent_response(raw_text), None
    except (ValidationError, ValueError) as exc:
        if isinstance(exc, ValidationError):
            details = "; ".join(
                f"{err['loc'][0] if err['loc'] else 'json'}: {err['msg']}"
                for err in exc.errors()
            )
            return None, details
        return None, f"JSON không hợp lệ: {exc}"


def classify_intent(
    user_message: str,
    max_retries: int = 2,
    chat_fn: Callable[..., dict[str, Any]] = chat,
) -> IntentClassification:
    """Phân loại ý định, trích order_id và phone; sai schema thì retry tối đa 2 lần."""
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": TRIAGE_SYSTEM_PROMPT},
        {"role": "user", "content": user_message},
    ]
    schema = IntentClassification.model_json_schema()
    total_attempts = 1 + max(0, max_retries)
    last_error = "Không rõ lỗi"

    for _attempt in range(total_attempts):
        reply = chat_fn(
            messages,
            json_schema=schema,
            schema_name="intent_classification",
        )
        raw = reply.get("content") or ""
        parsed, error = validate_intent_response(raw)
        if parsed is not None:
            return parsed

        last_error = error or "Phản hồi không khớp schema"
        messages.extend(
            [
                {"role": "assistant", "content": raw},
                {
                    "role": "user",
                    "content": (
                        f"Lỗi kiểm chứng schema: {last_error}. "
                        "Hãy trả về duy nhất JSON hợp lệ đúng schema."
                    ),
                },
            ]
        )

    raise ValueError(
        f"Phân loại ý định thất bại sau {max_retries} lần retry "
        f"(tổng {total_attempts} lần gọi): {last_error}"
    )
