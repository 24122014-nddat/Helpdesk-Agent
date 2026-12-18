"""[TV1] Pydantic schemas cho phân loại ý định (F1) và trích xuất memory fact (F3)."""

import re
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field, field_validator

IntentType = Literal[
    "track_order",
    "check_inventory",
    "policy_question",
    "return_refund",
    "complaint_ticket",
    "other",
]


def _normalize_null(value: Any) -> Optional[str]:
    if value is None:
        return None
    text = str(value).strip()
    if not text or text.lower() in {"null", "none", "n/a"}:
        return None
    return text


class IntentClassification(BaseModel):
    """Kết quả phân loại ý định & trích xuất mã đơn, SĐT (F1)."""

    intent: IntentType = Field(description="Ý định chính của khách hàng")
    order_id: Optional[str] = Field(
        default=None,
        description="Mã đơn hàng nếu khách đề cập (vd: SV1001); null nếu không có",
    )
    phone: Optional[str] = Field(
        default=None,
        description="Số điện thoại 10 chữ số bắt đầu bằng 0; null nếu không có",
    )

    @field_validator("order_id", mode="before")
    @classmethod
    def clean_order_id(cls, value: Any) -> Optional[str]:
        text = _normalize_null(value)
        return text.lstrip("#").strip().upper() if text else None

    @field_validator("phone", mode="before")
    @classmethod
    def clean_and_validate_phone(cls, value: Any) -> Optional[str]:
        text = _normalize_null(value)
        if text is None:
            return None
        cleaned = re.sub(r"[\s\-.]+", "", text)
        if cleaned.startswith("+84"):
            cleaned = "0" + cleaned[3:]
        if not re.fullmatch(r"0\d{9}", cleaned):
            raise ValueError("Số điện thoại phải gồm 10 chữ số bắt đầu bằng 0")
        return cleaned


class ExtractedFact(BaseModel):
    """Một fact bền vững về khách hàng dùng để ghi nhớ đa phiên (F3)."""

    key: str = Field(min_length=1, max_length=60, description="Khóa định danh fact, vd: clothing_size")
    fact: str = Field(min_length=1, max_length=300, description="Nội dung fact ngắn gọn")
    source: str = Field(min_length=1, description="Nguồn tạo fact, vd: session:abc123")


class FactExtractionResult(BaseModel):
    """Danh sách fact trích xuất từ tin nhắn khách hàng."""

    facts: list[ExtractedFact] = Field(default_factory=list)
