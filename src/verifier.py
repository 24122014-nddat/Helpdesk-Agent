"""[TV3] F10 (Nâng cao): Reviewer/Verifier kiểm câu trả lời và hỗ trợ luồng handoff."""

from src.contracts import RetrievalChunk, VerifierResult


def review_response(
    user_message: str,
    draft_answer: str,
    retrieved_chunks: list[RetrievalChunk],
) -> VerifierResult:
    """Kiểm tra câu trả lời nháp không sai chính sách trước khi gửi cho khách hàng."""
    return {
        "approved": True,
        "reason": "Stub verifier: chưa bật kiểm tra nâng cao.",
        "handoff": False,
        "revised_answer": None,
    }
