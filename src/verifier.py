"""[TV3] F10 (Nâng cao): Reviewer/Verifier kiểm câu trả lời trước khi gửi & luồng Handoff."""

from __future__ import annotations

import json
import os
import re
import unicodedata
from typing import Any, Callable, Optional

from src.contracts import RetrievalChunk, VerifierResult
from src.rag.citation_checker import check_citations_detailed, verify_citations

# Từ khóa khách hàng yêu cầu gặp nhân viên thật hoặc leo thang khiếu nại
_HUMAN_HANDOFF_USER_PATTERNS = (
    r"gap nhan vien",
    r"noi chuyen voi nguoi that",
    r"chuyen nhan vien",
    r"gap quan ly",
    r"tong dai vien",
    r"tu van vien that",
    r"khong muon noi voi bot",
    r"human agent",
    r"talk to (?:a )?human",
    r"bao cong an",
    r"luat su",
    r"kien shop",
    r"lua dao",
)

# Từ khóa draft đã chủ động chuyển nhân viên
_DRAFT_HANDOFF_PATTERNS = (
    r"chuyen.*nhan vien",
    r"nhan vien cskh se lien he",
    r"chuyen tiep.*ho tro",
)

# Dấu hiệu draft tự ý xác nhận đã hoàn tiền / chuyển tiền mà không qua bước duyệt mức 3
_UNAUTHORIZED_REFUND_PATTERNS = (
    r"da hoan tien thanh cong",
    r"da chuyen khoan hoan tien",
    r"shop da hoan lai tien",
    r"da xu ly hoan tien xong",
    r"hoan tien ngay lap tuc khong can duyet",
    r"tu dong hoan tien ngay",
)

_APPROVAL_QUALIFIER_PATTERNS = (
    r"cho.*phe duyet",
    r"sau khi.*phe duyet",
    r"can nhan vien.*duyet",
    r"can nhan vien.*xac nhan",
    r"chua duoc phe duyet",
)

_REVIEWER_SYSTEM_PROMPT = """Bạn là Reviewer/Verifier độc lập kiểm duyệt câu trả lời CSKH của shop Sợi Việt Studio trước khi gửi khách.
Nhiệm vụ của bạn:
1. Đối chiếu câu trả lời nháp với các đoạn tài liệu chính sách [doc#n] đã truy xuất.
2. CHẶN (approved=false) nếu câu trả lời:
   - Mâu thuẫn với chính sách trong tài liệu (ví dụ sai hạn 7 ngày đổi trả, sai ngưỡng freeship 500.000đ, sai quy định không cộng dồn voucher, sai thời gian hoàn tiền 3-5 ngày làm việc).
   - Thiếu trích dẫn [doc#n] hoặc bịa mã [doc#n] không có trong tài liệu truy xuất.
   - Tự ý hứa hẹn hoặc xác nhận đã hoàn tiền khi chưa qua bước nhân viên phê duyệt.
3. Nếu có thể sửa an toàn dựa trên tài liệu truy xuất, hãy viết `revised_answer` chính xác có gắn đúng `[doc#n]`. Nếu không đủ dữ liệu hoặc khách yêu cầu gặp người thật, đặt `handoff=true` và `revised_answer=null`.
Chỉ trả về JSON hợp lệ đúng 4 trường:
{"approved": true/false, "reason": "string", "handoff": true/false, "revised_answer": "string hoặc null"}"""


def _fold(text: str) -> str:
    """Chuẩn hóa tiếng Việt không dấu chữ thường để so khớp quy tắc ổn định."""
    normalized = (text or "").replace("đ", "d").replace("Đ", "d")
    decomposed = unicodedata.normalize("NFD", normalized)
    return "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn").lower()


def _matches_any(folded_text: str, patterns: tuple[str, ...]) -> bool:
    return any(re.search(pat, folded_text) for pat in patterns)


def build_handoff_summary(
    user_message: str,
    draft_answer: str,
    reason: str,
    retrieved_chunks: list[RetrievalChunk],
) -> dict[str, Any]:
    """Tạo gói tóm tắt ngữ cảnh có cấu trúc để chuyển tiếp cho nhân viên CSKH thật."""
    return {
        "handoff_required": True,
        "reason": reason,
        "customer_message": user_message,
        "draft_answer_preview": (draft_answer or "")[:300],
        "retrieved_doc_ids": [c["doc_id"] for c in retrieved_chunks],
        "retrieved_sources": sorted({c["source_file"] for c in retrieved_chunks}),
    }


def _detect_policy_contradictions(
    draft_answer: str,
    retrieved_chunks: list[RetrievalChunk],
) -> list[str]:
    """Kiểm tra bằng code các mâu thuẫn chính sách rõ ràng giữa câu trả lời nháp và chunk RAG."""
    if not retrieved_chunks:
        return []

    folded_draft = _fold(draft_answer)
    combined_chunks = _fold("\n".join(c["content"] for c in retrieved_chunks))
    contradictions: list[str] = []

    # 1) Mâu thuẫn thời hạn đổi trả (chính sách là 7 ngày)
    if "7 ngay" in combined_chunks and ("doi tra" in combined_chunks or "doi size" in combined_chunks):
        wrong_window = re.search(
            r"(?:doi tra|doi size|doi mau|hoan tien).{0,35}\b(10|14|15|30|60|90)\s*ngay\b"
            r"|\b(10|14|15|30|60|90)\s*ngay\b.{0,25}(?:doi tra|doi size|hoan tien)"
            r"|khong gioi han thoi gian doi tra",
            folded_draft,
        )
        if wrong_window:
            contradictions.append(
                "Câu trả lời nháp nêu sai thời hạn đổi trả (chính sách quy định tối đa 7 ngày kể từ ngày nhận hàng)."
            )

    # 2) Mâu thuẫn điều kiện miễn phí vận chuyển (chính sách là đơn từ 500.000đ)
    if "500.000" in combined_chunks and ("freeship" in combined_chunks or "mien phi van chuyen" in combined_chunks):
        wrong_freeship = re.search(
            r"(?:freeship|mien phi (?:van chuyen|giao hang|ship)).{0,25}(?:cho moi don|tat ca don|tu\s*(?:100|150|200|250|300)\.?000)",
            folded_draft,
        )
        if wrong_freeship:
            contradictions.append(
                "Câu trả lời nháp nêu sai ngưỡng miễn phí vận chuyển (chính sách áp dụng freeship cho đơn từ 500.000đ trở lên)."
            )

    # 3) Mâu thuẫn quy định không áp dụng chồng nhiều mã giảm giá
    if "khong ap dung" in combined_chunks and ("cong don" in combined_chunks or "chong nhieu ma" in combined_chunks):
        wrong_voucher = re.search(
            r"(?:duoc|co the)\s+(?:ap dung chong|cong don|dung chung|su dung cung luc).{0,25}(?:ma giam gia|voucher|2 ma|nhieu ma)",
            folded_draft,
        )
        if wrong_voucher:
            contradictions.append(
                "Câu trả lời nháp mâu thuẫn chính sách voucher (không áp dụng cộng dồn/chồng nhiều mã giảm giá trên cùng một đơn)."
            )

    # 4) Mâu thuẫn thời gian hoàn tiền (chính sách là 3-5 ngày làm việc)
    if "3 den 5 ngay lam viec" in combined_chunks or "3-5 ngay lam viec" in combined_chunks:
        wrong_refund_time = re.search(
            r"hoan tien.{0,20}(?:trong 1 gio|ngay tuc thi|ngay lap tuc|trong vong 30 phut)",
            folded_draft,
        )
        if wrong_refund_time:
            contradictions.append(
                "Câu trả lời nháp nêu sai thời gian hoàn tiền (chính sách quy định 3 đến 5 ngày làm việc sau khi duyệt và nhận lại hàng)."
            )

    return contradictions


def _extract_json_object(raw: str) -> Optional[dict[str, Any]]:
    """Tách đối tượng JSON từ phản hồi LLM (hỗ trợ cả trường hợp bọc trong ```json ... ```)."""
    text = (raw or "").strip()
    if not text:
        return None
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.DOTALL).strip()
    try:
        parsed = json.loads(text)
        return parsed if isinstance(parsed, dict) else None
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, flags=re.DOTALL)
        if not match:
            return None
        try:
            parsed = json.loads(match.group(0))
            return parsed if isinstance(parsed, dict) else None
        except json.JSONDecodeError:
            return None


def _run_llm_review(
    user_message: str,
    draft_answer: str,
    retrieved_chunks: list[RetrievalChunk],
    preliminary_issues: list[str],
    chat_fn: Callable[..., dict[str, Any]],
) -> Optional[VerifierResult]:
    """Gọi LLM đóng vai trò Reviewer độc lập để kiểm duyệt ngữ nghĩa và đề xuất bản sửa an toàn."""
    chunks_text = "\n\n".join(
        f"[{c['doc_id']}] ({c['source_file']}):\n{c['content']}" for c in retrieved_chunks
    ) or "(Không có tài liệu chính sách nào được truy xuất)"

    issues_text = "\n".join(f"- {item}" for item in preliminary_issues) if preliminary_issues else "Không có."
    user_prompt = (
        f"[Tin nhắn khách hàng]\n{user_message}\n\n"
        f"[Tài liệu chính sách đã truy xuất]\n{chunks_text}\n\n"
        f"[Câu trả lời nháp]\n{draft_answer}\n\n"
        f"[Cảnh báo từ kiểm tra tự động]\n{issues_text}\n\n"
        "Hãy đánh giá và trả về JSON đúng 4 trường: approved, reason, handoff, revised_answer."
    )

    try:
        reply = chat_fn(
            [
                {"role": "system", "content": _REVIEWER_SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0,
        )
    except Exception:  # noqa: BLE001
        return None

    parsed = _extract_json_object(reply.get("content") or "")
    if not parsed:
        return None

    approved = bool(parsed.get("approved", False))
    handoff = bool(parsed.get("handoff", False))
    reason = str(parsed.get("reason") or "Đã kiểm duyệt bởi LLM Reviewer.")
    revised = parsed.get("revised_answer")
    revised_str = str(revised).strip() if isinstance(revised, str) and revised.strip() else None

    # Nếu LLM đề xuất câu trả lời sửa nhưng vẫn lỗi trích dẫn [doc#n] -> không chấp nhận, chuyển handoff
    if not approved and revised_str and retrieved_chunks:
        cit_ok, _ = verify_citations(revised_str, retrieved_chunks)
        if not cit_ok:
            return {
                "approved": False,
                "reason": f"{reason} (Bản sửa từ Reviewer vẫn chưa đạt kiểm tra trích dẫn [doc#n], chuyển nhân viên.)",
                "handoff": True,
                "revised_answer": None,
            }

    return {
        "approved": approved,
        "reason": reason,
        "handoff": handoff,
        "revised_answer": revised_str,
    }


def _resolve_chat_fn(
    use_llm: Optional[bool],
    chat_fn: Optional[Callable[..., dict[str, Any]]],
) -> Optional[Callable[..., dict[str, Any]]]:
    """Xác định có gọi LLM Reviewer hay không mà không làm crash khi thiếu openai/API key."""
    if chat_fn is not None:
        return chat_fn
    should_use = (
        use_llm
        if use_llm is not None
        else os.environ.get("VERIFIER_USE_LLM", "false").strip().lower() == "true"
    )
    if not should_use:
        return None
    try:
        from src.llm_client import chat

        return chat
    except Exception:  # noqa: BLE001
        return None


def review_response(
    user_message: str,
    draft_answer: str,
    retrieved_chunks: list[RetrievalChunk],
    *,
    use_llm: Optional[bool] = None,
    chat_fn: Optional[Callable[..., dict[str, Any]]] = None,
) -> VerifierResult:
    """Kiểm tra câu trả lời nháp không sai chính sách, đủ [doc#n] và hỗ trợ luồng handoff (F10)."""
    # 1) Kiểm tra câu trả lời rỗng
    if not draft_answer or not draft_answer.strip():
        return {
            "approved": False,
            "reason": "Câu trả lời nháp bị rỗng, cần nhân viên CSKH hỗ trợ trực tiếp.",
            "handoff": True,
            "revised_answer": None,
        }

    folded_user = _fold(user_message)
    folded_draft = _fold(draft_answer)

    # 2) Kiểm tra yêu cầu chuyển nhân viên thật (Handoff)
    user_wants_human = _matches_any(folded_user, _HUMAN_HANDOFF_USER_PATTERNS)
    draft_mentions_handoff = _matches_any(folded_draft, _DRAFT_HANDOFF_PATTERNS)
    if user_wants_human:
        summary = build_handoff_summary(
            user_message,
            draft_answer,
            "Khách hàng yêu cầu làm việc trực tiếp với nhân viên CSKH hoặc có khiếu nại leo thang.",
            retrieved_chunks,
        )
        if draft_mentions_handoff:
            return {
                "approved": True,
                "reason": summary["reason"],
                "handoff": True,
                "revised_answer": None,
            }
        return {
            "approved": False,
            "reason": summary["reason"],
            "handoff": True,
            "revised_answer": None,
        }

    # 3) Chặn câu trả lời tự ý xác nhận đã hoàn tiền khi chưa có phê duyệt nhân viên (Mức 3)
    if _matches_any(folded_draft, _UNAUTHORIZED_REFUND_PATTERNS) and not _matches_any(
        folded_draft, _APPROVAL_QUALIFIER_PATTERNS
    ):
        return {
            "approved": False,
            "reason": (
                "Chặn câu trả lời vì tự ý xác nhận đã hoàn tiền khi chưa qua bước nhân viên CSKH phê duyệt (Mức 3)."
            ),
            "handoff": True,
            "revised_answer": None,
        }

    # 4) Thu thập các lỗi kiểm tra bằng code (Citation + Mâu thuẫn chính sách)
    preliminary_issues: list[str] = []
    if retrieved_chunks:
        cit_report = check_citations_detailed(draft_answer, retrieved_chunks)
        if not cit_report["valid"]:
            preliminary_issues.append(cit_report["reason"])
        preliminary_issues.extend(_detect_policy_contradictions(draft_answer, retrieved_chunks))

    # 5) Nếu bật LLM Reviewer (hoặc truyền chat_fn): gọi đánh giá ngữ nghĩa sâu hơn
    active_chat_fn = _resolve_chat_fn(use_llm, chat_fn)
    if active_chat_fn is not None:
        llm_res = _run_llm_review(
            user_message=user_message,
            draft_answer=draft_answer,
            retrieved_chunks=retrieved_chunks,
            preliminary_issues=preliminary_issues,
            chat_fn=active_chat_fn,
        )
        if llm_res is not None:
            # Không cho phép LLM bỏ qua lỗi nghiêm trọng mà kiểm tra bằng code đã phát hiện
            if preliminary_issues and llm_res["approved"]:
                return {
                    "approved": False,
                    "reason": " ".join(preliminary_issues),
                    "handoff": True,
                    "revised_answer": None,
                }
            return llm_res

    # 6) Kết luận dựa trên kiểm tra xác định (Rule-based Verifier)
    if preliminary_issues:
        return {
            "approved": False,
            "reason": " ".join(preliminary_issues),
            "handoff": True,
            "revised_answer": None,
        }

    if draft_mentions_handoff:
        return {
            "approved": True,
            "reason": "Agent chủ động đề nghị chuyển nhân viên CSKH hỗ trợ.",
            "handoff": True,
            "revised_answer": None,
        }

    return {
        "approved": True,
        "reason": "Câu trả lời đạt kiểm tra chính sách, trích dẫn [doc#n] và an toàn hoàn tiền.",
        "handoff": False,
        "revised_answer": None,
    }
