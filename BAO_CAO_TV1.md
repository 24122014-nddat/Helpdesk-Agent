# Báo cáo Công việc TV1 — Core Agent, Intent Triage, Memory & Tích hợp

Tài liệu tổng hợp toàn bộ phần việc của **Thành viên 1 (TV1)** đã hoàn thiện độc lập (không cần chờ các module của TV2–TV4), tuân thủ ranh giới file đã thống nhất trong [KeHoachPhanChiaCongViec.md](KeHoachPhanChiaCongViec.md) và [src/contracts.py](src/contracts.py).

---

## 1. Phạm vi & Ranh giới hoàn thành

- **Đã hoàn thành:** `F1` (Phân loại ý định Pydantic + retry), `F2-loop` (Vòng lặp ngân sách bước + phát hiện lặp), `F3` (Context compaction + Memory đa phiên kèm `source`, `date`), `src/llm_client.py` (retry/timeout + che giấu secret), `src/agent.py` (Hub tích hợp + bộ mock test độc lập), `cli.py`, và `tests/test_tv1_core.py`.
- **Không xung đột với thành viên khác:** Không chỉnh sửa `src/contracts.py`, `src/tools/*`, `src/rag/*`, `src/security/*`, `src/workflow/*`, `docs/*`, `skills/*`, `eval/*`, hay các file dữ liệu JSON dùng chung (`data/memory.json` vẫn giữ sạch `{}`).

---

## 2. Danh sách file đã triển khai & kiến thức áp dụng

| File | Vai trò chính | Demo khóa học áp dụng |
| :--- | :--- | :--- |
| [src/llm_client.py](src/llm_client.py) | Wrapper gọi `Qwen-27B` (timeout 45s, retry lỗi mạng tối đa 2 lần, parse tool arguments an toàn không crash, `estimate_tokens`, `redact_secrets` che key trước khi ghi log). | `common/llm.py` |
| [src/schemas.py](src/schemas.py) | Định nghĩa `IntentClassification` (`intent`, `order_id`, `phone` có chuẩn hóa & kiểm chứng số điện thoại 10 số) và `ExtractedFact` / `FactExtractionResult`. | `s1_01_structured_output.py` |
| [src/triage.py](src/triage.py) | **F1:** `classify_intent(user_message, max_retries=2)` gọi Structured Output, sai schema sẽ phản hồi lỗi cho LLM **retry tối đa 2 lần** (tổng tối đa 3 lần gọi) rồi báo lỗi rõ ràng. | `s1_01_structured_output.py` |
| [src/memory.py](src/memory.py) | **F3:** `CustomerMemory` lưu JSON ngoài model theo `customer_id` kèm bắt buộc **`source`** và **`date`** (fact mới ghi đè fact cũ); `extract_facts_from_message`; `compact_history` nén hội thoại cũ thành checkpoint có cấu trúc khi vượt `token_budget`; `SessionStore`. | `s2_01_context_compaction.py`, `s2_02_memory.py` |
| [src/agent.py](src/agent.py) | **F2-loop & Hub tích hợp:** Giữ `STATIC_SYSTEM_PROMPT` cố định ở đầu (không đặt timestamp/session_id ở prefix để tận dụng Prompt Caching); vòng lặp có `max_steps`, bộ phát hiện lặp `max_repeats`, xử lý lỗi tool an toàn; `default_dependencies()` nối sẵn TV2–TV4 (+ cờ `USE_MCP`); `build_mock_dependencies()` để TV1 chạy & test độc lập. | `s1_03_agent_loop.py`, `s1_04_stop_conditions.py`, `s2_03_prompt_caching.py` |
| [cli.py](cli.py) | CLI tương tác hỗ trợ `--mock` (test độc lập), `--budget`, `--max-repeats`, lệnh `/new` (mở phiên mới test F3), `/facts` (xem fact đã lưu), và luồng nhập duyệt `y/n` khi gặp `awaiting_approval`. | — |
| [tests/test_tv1_core.py](tests/test_tv1_core.py) | Bộ unit test độc lập kiểm tra toàn bộ F1, F2-loop, F3, Prompt Caching prefix, chặn Injection và che secret (chạy hoàn toàn bằng file tạm, không làm bẩn `data/`). | — |

---

## 3. Lịch sử các Commit của TV1

1. `859cbfb` — `feat(tv1): enhance LLM client resilience and add memory fact schemas` (`src/llm_client.py`, `src/schemas.py`)
2. `bd920ef` — `feat(tv1): implement F1 intent triage with max 2 validation retries` (`src/triage.py`)
3. `a38a527` — `feat(tv1): implement F3 context compaction and cross-session customer memory` (`src/memory.py`)
4. `688c079` — `feat(tv1): implement F2 agent loop, integration hub, CLI, and TV1 unit tests` (`src/agent.py`, `cli.py`, `tests/test_tv1_core.py`)
5. *(Commit này)* — `docs(tv1): add TV1 implementation report and integration notes` (`BAO_CAO_TV1.md`)

---

## 4. Kết quả kiểm thử đã chạy

1. **Kiểm tra cấu trúc & import (`python tests/test_scaffold.py`):**
   - Kết quả: **`SCAFFOLD_OK`** (exit code `0`).
2. **Unit test toàn bộ phần TV1 (`python tests/test_tv1_core.py`):**
   - Kết quả: **`TV1_CORE_TESTS_OK`** (exit code `0`), bao phủ:
     - Chuẩn hóa `order_id` (`#sv1001` → `SV1001`), `phone` (`+84 900-123-456` → `0900123456`), chặn `intent` sai `Literal`.
     - `classify_intent` retry tối đa 2 lần (3 lần gọi tổng cộng) và báo `ValueError` nếu vẫn sai.
     - `CustomerMemory` thêm/cập nhật/xóa và đọc lại ở phiên mới kèm `source` + `date`; `compact_history` giữ nguyên hội thoại ngắn và nén hội thoại dài thành 1 checkpoint giữ mã đơn đã trao đổi.
     - `run_agent` chạy happy path gọi tool, phát hiện lặp (`max_repeats=2` → `handoff`), chạm trần ngân sách (`max_steps=1` → `handoff`), tool không tồn tại không crash, guard chặn Injection (`blocked`), giữ nguyên tiền tố `STATIC_SYSTEM_PROMPT`, và nhớ fact từ Phiên 1 sang Phiên 2.
     - `redact_secrets` che chuỗi `sk-...` trước khi log.
3. **Smoke test trực tiếp trên model thật `Qwen-27B` (dùng `build_mock_dependencies()`):**
   - **Phiên 1 (`live-s1`, `KH_TEST`):** Input *"Đơn sv1001 của mình giao tới đâu rồi? Mình mặc size M nhé."* → `status=completed`, `intent=track_order`, gọi `lookup_order("SV1001")` và tự lưu fact size `M`.
   - **Phiên 2 (`live-s2`, cùng `KH_TEST`):** Input *"Kiểm tra giúp mình áo sơ mi linen còn size mình hay mặc không?"* → `status=completed`, `intent=check_inventory`, tự dùng fact size `M` từ Phiên 1 để tra tồn kho ra đúng **14 sản phẩm** giá **389.000đ**.

---

## 5. Hướng dẫn chạy nhanh cho TV1 & Nhóm

```bash
# Chạy bộ test khung & test độc lập của TV1 (không cần API key)
python tests/test_scaffold.py
python tests/test_tv1_core.py

# Chạy CLI tương tác ở chế độ mock (cần .env có FITAI_API_KEY)
python cli.py --mock
```

---

## 6. Ghi chú khi ghép nối với TV2, TV3, TV4

`default_dependencies()` trong [src/agent.py](src/agent.py) đã nối sẵn theo [src/contracts.py](src/contracts.py):
- **Khi TV2 hoàn thiện `src/tools/` & `src/mcp_client.py`:** `run_agent()` tự dùng `TOOL_REGISTRY`, `TOOL_SCHEMAS`, và chuyển `lookup_order` sang `lookup_order_via_mcp` khi `USE_MCP=true`.
- **Khi TV3 hoàn thiện `src/rag/`, `skills/`, `src/verifier.py`:** `run_agent()` tự nạp `SKILL.md` khi `intent == "return_refund"`, thu thập các chunk `[doc#n]` từ `search_policy`, kiểm tra trích dẫn qua `verify_citations()`, và chạy `review_response()` trước khi trả khách.
- **Khi TV4 hoàn thiện `src/workflow/refund_workflow.py`, `src/security/`, `eval/`:**
  - `check_injection()` và `log_event()` sẽ được gọi tự động ở mọi lượt chạy và mọi tool call.
  - Ở bước ghép Mốc 2 (Ngày 4), chỉ cần bổ sung điểm kích hoạt `run_refund_approval(...)` (lưu `thread_id` vào `_PENDING_APPROVALS` khi workflow trả trạng thái `awaiting_approval`); phần resume `approval_decision` trong `run_agent()` và prompt `y/n` trong `cli.py` đã sẵn sàng.
  - `eval/run_eval.py` chỉ cần import và gọi `run_agent(message, session_id=..., customer_id=...)` từ `src.agent`.
