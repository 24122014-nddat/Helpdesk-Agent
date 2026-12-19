"""[TV3] F6: Kiểm tra bằng code mọi ý chính sách đều có trích dẫn [doc#n] hợp lệ."""

from __future__ import annotations

import re
from typing import Any

from src.contracts import RetrievalChunk

CITATION_PATTERN = re.compile(r"\[doc#\d+\]")
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?\n])\s+")

# Dấu hiệu một câu có chứa nội dung/con số chính sách cần phải có trích dẫn [doc#n]
_POLICY_CLAIM_RE = re.compile(
    r"(?:\b\d+\s*(?:ngày|giờ|tháng|lần|%|cm|kg|đ|đồng|vnđ)\b"
    r"|\b\d{1,3}(?:\.\d{3})+\s*(?:đ|đồng|vnđ)?\b"
    r"|miễn phí|freeship|đổi trả|đổi size|hoàn tiền|tem mác|chưa giặt"
    r"|hóa đơn|vat|mã giảm giá|voucher|tích điểm|hạng\s+(?:đồng|bạc|vàng)"
    r"|hủy đơn|đồng kiểm|phí\s+(?:ship|giao hàng|vận chuyển)|thuốc tẩy|nước lạnh)",
    re.IGNORECASE,
)


def extract_citations(answer: str) -> list[str]:
    """Trích xuất danh sách mã doc#n duy nhất theo thứ tự xuất hiện trong câu trả lời."""
    if not answer:
        return []
    seen: set[str] = set()
    ordered: list[str] = []
    for match in CITATION_PATTERN.findall(answer):
        doc_id = match.strip("[]")
        if doc_id not in seen:
            seen.add(doc_id)
            ordered.append(doc_id)
    return ordered


def verify_citations(
    answer: str,
    retrieved_chunks: list[RetrievalChunk],
) -> tuple[bool, list[str]]:
    """Kiểm tra trích dẫn [doc#n] trong câu trả lời khớp với tập chunk đã truy xuất.

    Trả về (is_valid, found_doc_ids):
    - False nếu câu trả lời không có trích dẫn [doc#n] nào.
    - False nếu có bất kỳ [doc#n] nào không nằm trong retrieved_chunks (bịa mã tài liệu).
    - True nếu có ít nhất 1 trích dẫn và tất cả đều hợp lệ.
    """
    valid_ids = {chunk["doc_id"] for chunk in retrieved_chunks}
    found = extract_citations(answer)
    if not found or not valid_ids:
        return False, found
    is_valid = all(doc_id in valid_ids for doc_id in found)
    return is_valid, found


def check_citations_detailed(
    answer: str,
    retrieved_chunks: list[RetrievalChunk],
) -> dict[str, Any]:
    """Kiểm tra chi tiết trích dẫn [doc#n]: phát hiện bịa mã và câu chính sách thiếu trích dẫn."""
    valid_ids = {chunk["doc_id"] for chunk in retrieved_chunks}
    found = extract_citations(answer)
    valid_found = [doc_id for doc_id in found if doc_id in valid_ids]
    invalid_found = [doc_id for doc_id in found if doc_id not in valid_ids]

    sentences = [s.strip() for s in _SENTENCE_SPLIT_RE.split(answer or "") if s.strip()]
    policy_sentences = [s for s in sentences if _POLICY_CLAIM_RE.search(s)]
    uncited_policy_sentences = [
        s for s in policy_sentences if not CITATION_PATTERN.search(s)
    ]

    if policy_sentences:
        cited_count = len(policy_sentences) - len(uncited_policy_sentences)
        coverage_ratio = round(cited_count / len(policy_sentences), 4)
    else:
        coverage_ratio = 1.0 if valid_found else 0.0

    if not found:
        return {
            "valid": False,
            "citations": [],
            "valid_citations": [],
            "invalid_citations": [],
            "uncited_policy_sentences": uncited_policy_sentences,
            "coverage_ratio": 0.0,
            "reason": "Câu trả lời chính sách thiếu trích dẫn dạng [doc#n].",
        }

    if invalid_found:
        return {
            "valid": False,
            "citations": found,
            "valid_citations": valid_found,
            "invalid_citations": invalid_found,
            "uncited_policy_sentences": uncited_policy_sentences,
            "coverage_ratio": coverage_ratio,
            "reason": f"Phát hiện trích dẫn không tồn tại trong tập truy xuất: {invalid_found}.",
        }

    return {
        "valid": True,
        "citations": found,
        "valid_citations": valid_found,
        "invalid_citations": [],
        "uncited_policy_sentences": uncited_policy_sentences,
        "coverage_ratio": coverage_ratio,
        "reason": "Tất cả trích dẫn [doc#n] đều hợp lệ và khớp tài liệu đã truy xuất.",
    }
