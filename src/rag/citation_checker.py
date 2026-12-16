"""[TV3] F6: Kiểm tra bằng code mọi ý chính sách đều có trích dẫn [doc#n] hợp lệ."""

import re

from src.contracts import RetrievalChunk

CITATION_PATTERN = re.compile(r"\[doc#\d+\]")


def verify_citations(
    answer: str,
    retrieved_chunks: list[RetrievalChunk],
) -> tuple[bool, list[str]]:
    """Kiểm tra trích dẫn [doc#n] trong câu trả lời khớp với tập chunk đã truy xuất."""
    valid_ids = {chunk["doc_id"] for chunk in retrieved_chunks}
    found = [m.strip("[]") for m in CITATION_PATTERN.findall(answer)]
    if not found:
        return False, []
    is_valid = all(doc_id in valid_ids for doc_id in found)
    return is_valid, found
