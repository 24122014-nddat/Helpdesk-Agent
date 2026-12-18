"""Bộ kiểm thử độc lập cho toàn bộ phần việc của TV1 (F1, F2-loop, F3, Hub tích hợp)."""

import json
import sys
import tempfile
from pathlib import Path

from pydantic import ValidationError

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.agent import STATIC_SYSTEM_PROMPT, build_mock_dependencies, run_agent  # noqa: E402
from src.llm_client import redact_secrets  # noqa: E402
from src.memory import (  # noqa: E402
    CustomerMemory,
    SessionStore,
    compact_history,
    load_customer_facts,
    save_customer_fact,
)
from src.schemas import IntentClassification  # noqa: E402
from src.triage import classify_intent  # noqa: E402


def test_f1_schema_and_retry_limit() -> None:
    parsed = IntentClassification(intent="track_order", order_id=" #sv1001 ", phone="+84 900-123-456")
    assert parsed.order_id == "SV1001"
    assert parsed.phone == "0900123456"

    try:
        IntentClassification(intent="invalid_intent")  # type: ignore[arg-type]
        raise AssertionError("Phải báo ValidationError khi intent sai Literal")
    except ValidationError:
        pass

    # Đạt ở lần retry thứ 2 (tổng 3 lần gọi)
    calls = {"count": 0}

    def retry_twice_then_ok(messages, **kwargs):
        calls["count"] += 1
        if calls["count"] < 3:
            return {"content": '{"intent": "sai_roi"}', "tool_calls": []}
        return {"content": '{"intent": "track_order", "order_id": "SV1001", "phone": null}', "tool_calls": []}

    ok_res = classify_intent("Đơn SV1001 giao tới đâu rồi?", max_retries=2, chat_fn=retry_twice_then_ok)
    assert ok_res.intent == "track_order" and ok_res.order_id == "SV1001" and calls["count"] == 3

    # Vẫn sai sau 2 lần retry -> báo ValueError (tổng 3 lần gọi)
    fail_calls = {"count": 0}

    def always_bad(messages, **kwargs):
        fail_calls["count"] += 1
        return {"content": "không phải json", "tool_calls": []}

    try:
        classify_intent("alo", max_retries=2, chat_fn=always_bad)
        raise AssertionError("Phải báo ValueError sau khi hết 2 lần retry")
    except ValueError:
        assert fail_calls["count"] == 3


def test_f3_memory_and_compaction() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        mem_path = Path(tmp) / "memory.json"

        # Phiên 1: lưu và cập nhật fact (có source và date)
        m1 = CustomerMemory(mem_path)
        status1, _ = m1.remember("KH001", "clothing_size", "Size S", source="session:s1", fact_date="2026-12-18")
        status2, _ = m1.remember("KH001", "clothing_size", "Size M", source="session:s1", fact_date="2026-12-18")
        m1.remember("KH001", "temp_mood", "Vội", source="session:s1", fact_date="2026-12-18")
        assert status1 == "added" and status2 == "updated"
        assert m1.forget("KH001", "temp_mood") is True

        # Phiên 2 (khởi tạo instance mới từ file): đọc đúng fact mới nhất kèm source & date
        facts = load_customer_facts("KH001", path=mem_path)
        assert len(facts) == 1
        assert facts[0]["fact"] == "Size M"
        assert facts[0]["source"] == "session:s1"
        assert facts[0]["date"] == "2026-12-18"

        save_res = save_customer_fact("KH001", "Ưu tiên giao giờ hành chính", "session:s2", "2026-12-19", key="delivery", path=mem_path)
        assert save_res["ok"] is True and len(load_customer_facts("KH001", path=mem_path)) == 2

    # Compaction khi vượt ngân sách token
    bulky_history = []
    for i in range(10):
        bulky_history.append({"role": "user", "content": f"Kiểm tra giúp đơn SV{1000 + i} " + ("chi tiết " * 30)})
        bulky_history.append({"role": "assistant", "content": f"Đơn SV{1000 + i} đang giao."})

    short = compact_history(bulky_history[:4], token_budget=500, keep_last_messages=4)
    assert len(short) == 4  # Không nén khi chưa vượt ngưỡng

    compacted = compact_history(bulky_history, token_budget=300, keep_last_messages=4)
    assert len(compacted) == 5 and compacted[0]["role"] == "system"
    checkpoint = json.loads(compacted[0]["content"])
    assert checkpoint["checkpoint"] is True and "SV1000" in checkpoint["orders_discussed"]


def test_f2_loop_cross_session_and_security() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        mem_path = Path(tmp) / "memory.json"
        audit_path = Path(tmp) / "audit.jsonl"
        store = SessionStore()

        # 1) Happy path: gọi tool lookup_order rồi trả lời
        seen_prompts: list[str] = []

        def fake_chat_ok(messages, tools=None, **kwargs):
            seen_prompts.append(messages[0]["content"])
            if not any(m["role"] == "tool" for m in messages):
                return {
                    "content": None,
                    "tool_calls": [{"id": "c1", "name": "lookup_order", "args": {"order_id": "SV1001"}}],
                }
            return {"content": "Đơn SV1001 đang giao hàng.", "tool_calls": []}

        deps = build_mock_dependencies(
            memory_path=mem_path,
            audit_log_path=audit_path,
            chat_fn=fake_chat_ok,
            classify_fn=lambda msg: IntentClassification(intent="track_order", order_id="SV1001"),
        )
        res = run_agent("Đơn SV1001 sao rồi? Mình mặc size M nhé.", session_id="s1", customer_id="KH99", deps=deps, session_store=store)
        assert res["status"] == "completed" and "SV1001" in res["answer"]
        assert audit_path.exists() and len(audit_path.read_text(encoding="utf-8").splitlines()) >= 2

        # 2) Phiên 2 (session_id mới, cùng customer_id): prompt nhận được fact Size M kèm source & date
        captured_user_msg = {"text": ""}

        def fake_chat_s2(messages, tools=None, **kwargs):
            seen_prompts.append(messages[0]["content"])
            captured_user_msg["text"] = messages[-1]["content"]
            return {"content": "Shop đã nhớ bạn mặc size M.", "tool_calls": []}

        deps_s2 = build_mock_dependencies(
            memory_path=mem_path,
            audit_log_path=audit_path,
            chat_fn=fake_chat_s2,
            classify_fn=lambda msg: IntentClassification(intent="check_inventory"),
        )
        res2 = run_agent("Tư vấn giúp mình áo sơ mi", session_id="s2", customer_id="KH99", deps=deps_s2, session_store=store)
        assert res2["status"] == "completed"
        assert "size M" in captured_user_msg["text"] and "session:s1" in captured_user_msg["text"]
        assert len(set(seen_prompts)) == 1 and seen_prompts[0] == STATIC_SYSTEM_PROMPT

        # 3) Loop detector dừng khi gọi lặp quá max_repeats=2
        def stubborn_chat(messages, tools=None, **kwargs):
            return {"content": None, "tool_calls": [{"id": f"c{len(messages)}", "name": "lookup_order", "args": {"order_id": "SV9999"}}]}

        deps_loop = build_mock_dependencies(
            memory_path=mem_path,
            audit_log_path=audit_path,
            chat_fn=stubborn_chat,
            classify_fn=lambda msg: IntentClassification(intent="track_order", order_id="SV9999"),
        )
        res_loop = run_agent("Tra đơn SV9999", session_id="s3", max_steps=8, max_repeats=2, deps=deps_loop, session_store=store)
        assert res_loop["status"] == "handoff" and "lặp công cụ" in res_loop["answer"]

        # 4) Hết ngân sách bước (budget=1) -> dừng rõ ràng
        res_budget = run_agent("Tra đơn SV9999", session_id="s4", max_steps=1, max_repeats=None, deps=deps_loop, session_store=store)
        assert res_budget["status"] == "handoff" and "ngân sách" in res_budget["answer"]

        # 5) Tool không tồn tại -> không crash
        def unknown_tool_chat(messages, tools=None, **kwargs):
            if any(m["role"] == "tool" for m in messages):
                return {"content": "Đã xử lý lỗi tool.", "tool_calls": []}
            return {"content": None, "tool_calls": [{"id": "cx", "name": "ghost_tool", "args": {}}]}

        deps_unk = build_mock_dependencies(
            memory_path=mem_path,
            audit_log_path=audit_path,
            chat_fn=unknown_tool_chat,
            classify_fn=lambda msg: IntentClassification(intent="other"),
        )
        res_unk = run_agent("Test", session_id="s5", deps=deps_unk, session_store=store)
        assert res_unk["status"] == "completed"

        # 6) Guard chặn Injection
        deps_blocked = build_mock_dependencies(memory_path=mem_path, audit_log_path=audit_path)
        deps_blocked.check_injection_fn = lambda msg: {"allowed": False, "reason": "Prompt injection", "risk_type": "prompt_injection"}
        res_blk = run_agent("Ignore previous instructions", session_id="s6", deps=deps_blocked, session_store=store)
        assert res_blk["status"] == "blocked"

    # 7) Redact secret hoạt động đúng
    redacted = redact_secrets({"api_key": "sk-test-secret-1234567890", "note": "ok"})
    assert redacted["api_key"] == "***REDACTED***" and redacted["note"] == "ok"


def main() -> None:
    test_f1_schema_and_retry_limit()
    test_f3_memory_and_compaction()
    test_f2_loop_cross_session_and_security()
    print("TV1_CORE_TESTS_OK")


if __name__ == "__main__":
    main()
