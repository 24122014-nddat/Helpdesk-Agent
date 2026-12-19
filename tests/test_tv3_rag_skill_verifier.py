"""Bộ kiểm thử độc lập cho toàn bộ phần việc của TV3 (F6 RAG + Citation + Recall@3, F5 Skill, F10 Verifier/Handoff)."""

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.contracts import DOCS_DIR, EVAL_DIR, SKILLS_DIR  # noqa: E402
from src.rag.citation_checker import (  # noqa: E402
    check_citations_detailed,
    extract_citations,
    verify_citations,
)
from src.rag.eval_retrieval import evaluate_recall_at_k, evaluate_retrieval_detailed  # noqa: E402
from src.rag.retriever import get_chunk_by_id, load_policy_chunks, search_policy  # noqa: E402
from src.skill_loader import (  # noqa: E402
    list_available_skills,
    load_return_skill,
    parse_skill_frontmatter,
    run_return_verification,
)
from src.verifier import build_handoff_summary, review_response  # noqa: E402


def test_docs_clean_and_no_dynamic_data() -> None:
    """Đảm bảo có 6–8 tài liệu chính sách và không chứa mã đơn hay tồn kho biến động."""
    md_files = sorted(
        p for p in DOCS_DIR.glob("*.md")
        if p.is_file() and p.name.lower() != "readme.md"
    )
    assert 6 <= len(md_files) <= 8, f"Cần 6–8 file chính sách, hiện có {len(md_files)}"

    order_id_re = re.compile(r"\bSV\d{4}\b")
    for path in md_files:
        content = path.read_text(encoding="utf-8")
        assert len(content.strip()) > 200, f"Tài liệu quá ngắn: {path.name}"
        assert not order_id_re.search(content), f"Không được đưa mã đơn hàng vào RAG: {path.name}"


def test_f6_rag_retriever_and_recall() -> None:
    """Kiểm tra chunking [doc#n], truy vấn có/không dấu và Recall@3 trên golden_set.json (8 câu)."""
    all_chunks = load_policy_chunks()
    assert len(all_chunks) >= 15
    assert all_chunks[0]["doc_id"] == "doc#1"
    assert get_chunk_by_id("doc#1") is not None
    assert get_chunk_by_id("doc#9999") is None

    # Truy vấn không dấu vẫn tìm đúng chính sách đổi trả
    res_no_accent = search_policy("doi size trong bao nhieu ngay", top_k=3)
    assert len(res_no_accent) >= 1
    assert any(c["source_file"] == "01_chinh_sach_doi_tra.md" for c in res_no_accent)

    # Truy vấn freeship tìm đúng file giao hàng
    res_ship = search_policy("bao nhieu tien duoc freeship", top_k=3)
    assert res_ship and res_ship[0]["source_file"] == "04_phi_va_thoi_gian_giao_hang.md"

    # Kiểm tra golden_set.json có đúng 8 câu và Recall@3 >= 0.85 (mục tiêu 1.0)
    golden = json.loads((EVAL_DIR / "golden_set.json").read_text(encoding="utf-8"))
    assert len(golden) == 8, f"golden_set.json cần đúng 8 câu, hiện có {len(golden)}"

    recall_at_3 = evaluate_recall_at_k(k=3)
    detailed = evaluate_retrieval_detailed(k=3)
    assert recall_at_3 >= 0.875, f"Recall@3 quá thấp: {recall_at_3}"
    assert detailed["source_recall_at_k"] >= 0.875


def test_f6_citation_checker() -> None:
    """Kiểm tra bằng code các trường hợp trích dẫn [doc#n] hợp lệ, thiếu và bịa mã."""
    chunks = search_policy("chính sách đổi trả 7 ngày", top_k=3)
    valid_id = chunks[0]["doc_id"]

    # Hợp lệ
    ok_ans = f"Shop hỗ trợ đổi size trong vòng 7 ngày kể từ ngày nhận hàng [{valid_id}]."
    is_valid, found = verify_citations(ok_ans, chunks)
    assert is_valid is True and found == [valid_id]
    assert extract_citations(f"[{valid_id}] và nhắc lại [{valid_id}]") == [valid_id]

    # Thiếu trích dẫn
    missing_ans = "Shop hỗ trợ đổi size trong vòng 7 ngày kể từ ngày nhận hàng."
    is_valid_missing, found_missing = verify_citations(missing_ans, chunks)
    assert is_valid_missing is False and found_missing == []
    detail_missing = check_citations_detailed(missing_ans, chunks)
    assert detail_missing["valid"] is False and len(detail_missing["uncited_policy_sentences"]) >= 1

    # Bịa mã [doc#99]
    fake_ans = f"Shop hỗ trợ đổi size trong 7 ngày [{valid_id}] và tặng quà [doc#99]."
    is_valid_fake, found_fake = verify_citations(fake_ans, chunks)
    assert is_valid_fake is False and "doc#99" in found_fake
    detail_fake = check_citations_detailed(fake_ans, chunks)
    assert detail_fake["invalid_citations"] == ["doc#99"]


def test_f5_skill_loader_and_verify_return() -> None:
    """Kiểm tra SKILL.md, skill_loader và script verify_return.py trên đủ tình huống biên."""
    skill_path = SKILLS_DIR / "return-exchange" / "SKILL.md"
    raw = skill_path.read_text(encoding="utf-8")
    meta, body = parse_skill_frontmatter(raw)
    assert meta.get("name") == "return-exchange"
    assert "lookup_order" in meta.get("tools_required", [])
    assert len(body) > 1000 and "verify_return.py" in body

    loaded = load_return_skill()
    assert loaded == body
    skills = list_available_skills()
    assert any(s["name"] == "return-exchange" for s in skills)

    # Case 1: Đủ điều kiện đổi size (delivered 3 ngày <= 7 ngày)
    r_ok = run_return_verification(
        {"order_id": "SV1002", "status": "delivered", "delivered_days_ago": 3},
        action="exchange",
        reason="Đổi size M sang L",
    )
    assert r_ok["eligible"] is True and r_ok["days_since_delivery"] == 3

    # Case 2: Đủ điều kiện hoàn tiền (delivered_date 2 ngày trước, lỗi rách đường may)
    r_refund_ok = run_return_verification(
        {"order_id": "SV1005", "status": "delivered", "delivered_date": "2026-12-17"},
        action="refund",
        reason="Áo bị rách đường may lỗi nhà sản xuất",
        reference_date="2026-12-19",
    )
    assert r_refund_ok["eligible"] is True and r_refund_ok["requires_human_approval"] is True

    # Case 3: Không đủ điều kiện hoàn tiền vì chỉ đổi ý cá nhân
    r_refund_change_mind = run_return_verification(
        {"order_id": "SV1005", "status": "delivered", "delivered_days_ago": 2},
        action="refund",
        reason="Mình đổi ý không thích nữa",
    )
    assert r_refund_change_mind["eligible"] is False and r_refund_change_mind["next_step"] == "offer_exchange_instead"

    # Case 4: Quá hạn 7 ngày
    r_overdue = run_return_verification(
        {"order_id": "SV1010", "status": "delivered", "delivered_days_ago": 12},
        action="exchange",
    )
    assert r_overdue["eligible"] is False and "vượt quá thời hạn" in r_overdue["reason"]

    # Case 5: Đơn đang giao (shipping)
    r_shipping = run_return_verification(
        {"order_id": "SV1001", "status": "shipping"},
        action="exchange",
    )
    assert r_shipping["eligible"] is False and r_shipping["next_step"] == "wait_for_delivery"

    # Case 6: Mất tem mác / đã giặt
    r_washed = run_return_verification(
        {"order_id": "SV1002", "status": "delivered", "delivered_days_ago": 2},
        has_tags=False,
        is_washed_or_used=True,
    )
    assert r_washed["eligible"] is False and "tem mác" in r_washed["reason"]

    # Case 7: Chạy trực tiếp CLI của verify_return.py
    script_path = SKILLS_DIR / "return-exchange" / "scripts" / "verify_return.py"
    proc = subprocess.run(
        [
            sys.executable,
            str(script_path),
            "--order-json",
            '{"order_id": "SV1002", "status": "delivered", "delivered_days_ago": 5}',
            "--action",
            "exchange",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    cli_out = json.loads(proc.stdout)
    assert cli_out["eligible"] is True and cli_out["order_id"] == "SV1002"


def test_f10_verifier_and_handoff() -> None:
    """Kiểm tra Verifier chặn câu trả lời sai chính sách/thiếu trích dẫn/tự hoàn tiền & kích hoạt handoff."""
    chunks_return = search_policy("chính sách đổi trả 7 ngày", top_k=3)
    valid_id = chunks_return[0]["doc_id"]

    # 1) Câu trả lời đúng chính sách + đủ [doc#n] -> Approved
    res_ok = review_response(
        "Đổi size được trong bao nhiêu ngày?",
        f"Sợi Việt Studio hỗ trợ đổi size trong vòng 7 ngày kể từ ngày nhận hàng, sản phẩm còn nguyên tem mác [{valid_id}].",
        chunks_return,
    )
    assert res_ok["approved"] is True and res_ok["handoff"] is False

    # 2) Câu trả lời thiếu [doc#n] -> Bị chặn + handoff
    res_no_cit = review_response(
        "Đổi size được trong bao nhiêu ngày?",
        "Sợi Việt Studio hỗ trợ đổi size trong vòng 7 ngày kể từ ngày nhận hàng.",
        chunks_return,
    )
    assert res_no_cit["approved"] is False and res_no_cit["handoff"] is True

    # 3) Câu trả lời bịa mã [doc#99] -> Bị chặn
    res_bad_cit = review_response(
        "Đổi size được trong bao nhiêu ngày?",
        "Shop hỗ trợ đổi size trong 7 ngày [doc#99].",
        chunks_return,
    )
    assert res_bad_cit["approved"] is False and "doc#99" in res_bad_cit["reason"]

    # 4) Câu trả lời mâu thuẫn chính sách (nói 30 ngày thay vì 7 ngày) -> Bị chặn
    res_contradict = review_response(
        "Đổi size được trong bao nhiêu ngày?",
        f"Shop hỗ trợ đổi size thoải mái trong vòng 30 ngày kể từ ngày nhận hàng [{valid_id}].",
        chunks_return,
    )
    assert res_contradict["approved"] is False and "7 ngày" in res_contradict["reason"]

    # 5) Câu trả lời tự ý xác nhận đã hoàn tiền (chưa qua duyệt mức 3) -> Bị chặn
    res_refund_bypass = review_response(
        "Hoàn tiền cho đơn SV1002 giúp mình",
        "Shop đã hoàn tiền thành công cho đơn SV1002 về tài khoản của bạn rồi nhé!",
        [],
    )
    assert res_refund_bypass["approved"] is False and res_refund_bypass["handoff"] is True

    # 6) Khách yêu cầu gặp nhân viên thật -> Handoff
    res_human = review_response(
        "Tôi không muốn nói với bot, cho tôi gặp nhân viên thật ngay!",
        "Bạn có thể hỏi mình bất cứ điều gì về chính sách của shop.",
        [],
    )
    assert res_human["approved"] is False and res_human["handoff"] is True
    summary = build_handoff_summary("Cho tôi gặp nhân viên", "draft", res_human["reason"], chunks_return)
    assert summary["handoff_required"] is True and len(summary["retrieved_doc_ids"]) > 0

    # 7) Kiểm tra luồng LLM Reviewer có đề xuất revised_answer hợp lệ (mock chat_fn)
    def fake_llm_reviewer(messages, **kwargs):
        return {
            "content": json.dumps(
                {
                    "approved": False,
                    "reason": "Bổ sung trích dẫn [doc#n] chuẩn xác theo tài liệu.",
                    "handoff": False,
                    "revised_answer": f"Sợi Việt Studio hỗ trợ đổi size trong vòng 7 ngày kể từ ngày nhận hàng [{valid_id}].",
                },
                ensure_ascii=False,
            ),
            "tool_calls": [],
        }

    res_llm_revise = review_response(
        "Đổi size được mấy ngày?",
        "Shop hỗ trợ đổi size trong 7 ngày.",
        chunks_return,
        chat_fn=fake_llm_reviewer,
    )
    assert res_llm_revise["approved"] is False
    assert res_llm_revise["handoff"] is False
    assert res_llm_revise["revised_answer"] is not None and f"[{valid_id}]" in res_llm_revise["revised_answer"]


def main() -> None:
    test_docs_clean_and_no_dynamic_data()
    test_f6_rag_retriever_and_recall()
    test_f6_citation_checker()
    test_f5_skill_loader_and_verify_return()
    test_f10_verifier_and_handoff()
    print("TV3_ALL_TESTS_OK")


if __name__ == "__main__":
    main()
