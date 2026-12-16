"""[TV3] F6: Chunking & Retrieval tài liệu chính sách từ docs/ kèm mã [doc#n]."""

from src.contracts import RetrievalChunk


def search_policy(query: str, top_k: int = 3) -> list[RetrievalChunk]:
    """Truy xuất top_k đoạn chính sách liên quan từ docs/ kèm doc_id dạng doc#n."""
    return []
