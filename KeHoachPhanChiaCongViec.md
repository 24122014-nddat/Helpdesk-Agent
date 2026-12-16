# Kế hoạch Triển khai & Phân chia Công việc Song song — Project 1 tuần: Helpdesk Agent

Tài liệu này giúp nhóm **4 thành viên** (đều đã hoàn thành Lab 1) họp chốt nhanh định hướng doanh nghiệp hư cấu, thống nhất **interface contracts** để **4 người code song song ngay từ Ngày 1 mà không phải chờ nhau**, bám sát toàn bộ 10 tính năng và Rubric 10 điểm trong [de_bai_project_1_tuan.pdf](file:///d:/hcmus/HK5/AgenticAI-mini-course/Project%201/de_bai_project_1_tuan.pdf).

---

## 1. Tổng quan Project & Mục tiêu Rubric 10 điểm

Khác với Lab 1 (bản POC tối thiểu ở mức phân loại + 2 tool đọc + vòng lặp cơ bản), Project 1 tuần yêu cầu xây dựng một **hệ thống Harness hoàn chỉnh** cho Helpdesk Agent:

| Hạng mục | Điểm | Tiêu chí đạt đủ điểm |
| :--- | :---: | :--- |
| **8 tính năng bắt buộc (F1–F8)** | **6,0** *(0,75/tính năng)* | Chạy đúng trên dữ liệu mẫu, có trace JSONL chứng minh, đạt đúng cột **"Đạt khi"** trong đề bài. |
| **Eval** | **2,0** | 10 case (`eval/cases.json`) chạy bằng **1 lệnh**, `k ≥ 3` **(1,0đ)**; có kết quả ≥ 3 case Prompt Injection **(0,5đ)**; có **so sánh trước & sau một thay đổi**, nêu rõ có regression hay không **(0,5đ)**. |
| **README & Video demo** | **1,0** | Người khác `git clone` về chạy được theo `README.md` (kèm sơ đồ kiến trúc, bảng phân quyền Tool mức 0–3, kết quả eval, giới hạn); Video tối đa **3 phút** đủ 4 tình huống: *tra đơn, hỏi chính sách có trích dẫn, hoàn tiền có duyệt, 1 ca Injection bị chặn*. |
| **2 tính năng nâng cao (F9–F10)** | **1,0** *(0,5/tính năng)* | **F9:** API đơn hàng expose qua MCP Server; **F10:** Reviewer kiểm câu trả lời trước khi gửi + luồng handoff nhân viên thật. |

> **Lưu ý tránh bị trừ điểm nặng ("Bẫy mất điểm"):**
> - **Lộ API key thật** trong repo, log hoặc trace: **trừ 1,0 điểm** (luôn dùng `.env.example` + `.gitignore`, rà trace trước khi commit).
> - **Số liệu eval trong `README.md` không khớp với `runs/`:** hạng mục Eval **0 điểm**.
> - **Dùng dữ liệu cá nhân thật / mạo danh doanh nghiệp có thật:** tính năng liên quan **0 điểm**.
> - **Đưa trạng thái đơn hàng, tồn kho vào kho RAG:** sai quy định đề bài — dữ liệu biến động phải **tra qua Tool**, RAG chỉ chứa tài liệu chính sách & FAQ.

---

## 2. Doanh nghiệp hư cấu mẫu: Shop quần áo **Sợi Việt Studio**

Vì cả 4 thành viên đã quen mô hình bán lẻ từ Lab 1, chọn **shop quần áo trực tuyến** là phương án rất dễ hiểu nghiệp vụ, dễ thiết kế dữ liệu phong phú cho đổi size / đổi màu / hoàn tiền / kiểm tra tồn kho và dễ demo trực quan.

### Thông tin cơ bản (dùng làm mẫu cho cuộc họp)
- **Tên doanh nghiệp hư cấu:** **Sợi Việt Studio** *(Thương hiệu thời trang ứng dụng hư cấu, không trùng tên thương hiệu thật).*
- **Kênh bán hàng:** Website & Chat CSKH trực tuyến (TP.HCM), giao hàng toàn quốc, giờ hỗ trợ 08:00 – 22:00.
- **Sản phẩm chủ lực (≥ 10 SKU trong `data/inventory.json`):**
  - *Áo:* Áo thun Cotton Cổ Tròn, Áo Polo Pique Thoáng Khí, Áo Sơ mi Linen Tay Dài, Áo Khoác Gió Chống Nắng UV.
  - *Quần & Váy:* Quần Jean Ống Suông, Quần Kaki Chinos, Quần Short Nỉ, Chân Váy Midi Xếp Ly.
  - *Phụ kiện:* Túi Tote Canvas Sợi Việt, Mũ Lưỡi Trai Kaki.
  - Mỗi SKU có các biến thể **size (`S`, `M`, `L`, `XL`)**, **màu sắc**, **giá bán (VNĐ)** và **số lượng tồn kho theo biến thể**.
- **Đơn hàng hư cấu (≥ 20 đơn `SV1001`–`SV1022` trong `data/orders.json`):**
  - Bao phủ đủ kịch bản test: `preparing` (đang đóng gói), `shipping` (đang giao), `delivered` trong hạn 7 ngày (đủ điều kiện đổi trả/hoàn tiền), `delivered` quá 7 ngày (từ chối hoàn tiền theo chính sách), `cancelled`, `returned`...
  - Dùng SĐT giả lập an toàn (ví dụ đầu số `0900xxxxxx`) và tên khách hàng hư cấu.
- **Kho tài liệu chính sách & FAQ (`docs/`, 6–8 file `.md` cho RAG):**
  1. `01_chinh_sach_doi_tra.md` (đổi size/đổi mẫu trong 7 ngày, điều kiện còn tem mác, chưa giặt)
  2. `02_chinh_sach_hoan_tien.md` (hoàn tiền khi lỗi nhà sản xuất / giao sai, quy trình duyệt)
  3. `03_bang_size.md` (bảng quy đổi chiều cao, cân nặng theo size S–XL)
  4. `04_phi_va_thoi_gian_giao_hang.md` (nội thành, ngoại thành, freeship)
  5. `05_huong_dan_bao_quan.md` (giặt ủi vải linen, cotton, áo khoác UV)
  6. `06_thanh_vien_va_uu_dai.md` (tích điểm, mã giảm giá không áp dụng chồng)
  7. `07_faq_dat_hang.md` (hủy đơn, xuất hóa đơn, thanh toán COD/chuyển khoản)

> **Ghi chú hoán đổi lĩnh vực sau cuộc họp:** Nếu sau buổi họp nhóm chọn doanh nghiệp khác (phòng khám, trung tâm ngoại ngữ, shop giày, cửa hàng điện máy...), nhóm **chỉ cần thay nội dung trong `data/`, `docs/`, `skills/` và `eval/cases.json`**; toàn bộ kiến trúc 4 người và các interface contract ở Mục 4 vẫn giữ nguyên 100%.

---

## 3. Agenda Cuộc họp Kickoff (45–60 phút)

Mục tiêu cuộc họp là **chốt xong toàn bộ giao diện ghép nối** để ngay sau cuộc họp, 4 người mở 4 nhánh Git và code song song luôn:

1. **Phút 0–15 | Chốt doanh nghiệp hư cấu & quy tắc dữ liệu:**
   - Dùng luôn mẫu **Sợi Việt Studio** hoặc chốt tên/lĩnh vực khác nếu cả nhóm thống nhất.
   - Chốt danh sách mã đơn mẫu, danh sách tài liệu `docs/` và các tình huống đổi trả/hoàn tiền cốt lõi.
2. **Phút 15–30 | Chốt Tech Stack chung:**
   - **Ngôn ngữ & thư viện:** Python 3.11+, `openai`, `pydantic>=2.0`, `langgraph` (dùng cho **F7** `interrupt()` + checkpointer để đạt đúng tiêu chí đề bài), `mcp` (cho **F9**).
   - **LLM API:** `https://api-fit.hcmus.edu.vn/v1`, model `Qwen-27B` (đọc từ `.env`).
3. **Phút 30–50 | Chốt `src/contracts.py` & Bảng phân quyền Tool (mức 0–3):**
   - Khóa cứng chữ ký hàm, kiểu dữ liệu vào/ra giữa 4 phần (Mục 4 bên dưới). Ai cũng dựa vào contract này để tự viết mock/stub test độc lập.
4. **Phút 50–60 | Chia nhánh Git & lịch chốt 3 mốc ghép:**
   - Tạo repo nhóm, merge commit khung ban đầu (`contracts.py`, `.gitignore`, `.env.example`, `requirements.txt`), chia 4 branch `feat/tv1-core`, `feat/tv2-tools-mcp`, `feat/tv3-rag-skill-verifier`, `feat/tv4-workflow-security-eval`.

---

## 4. Kiến trúc song song ("Không ai phải chờ ai")

### 4.1. Cây thư mục phân sở hữu rõ ràng (không đụng file nhau)

```text
helpdesk-agent/
├── README.md                          # [Cả nhóm / TV1+TV4 chốt số liệu]
├── requirements.txt                   # [Khung chung - Ngày 1]
├── .env.example                       # [Khung chung - Ngày 1]
├── .gitignore                         # [Khung chung - Ngày 1]
├── src/
│   ├── contracts.py                   # [KHÓA CHUNG NGÀY 1] Interface & TypedDict/BaseModel dùng chung
│   ├── llm_client.py                  # [TV1] Wrapper gọi Qwen-27B (có retry/timeout)
│   ├── schemas.py                     # [TV1] Pydantic schemas (Triage, MemoryFact, ...)
│   ├── triage.py                      # [TV1] F1: Phân loại ý định + trích mã đơn, SĐT
│   ├── memory.py                      # [TV1] F3: Nhớ hội thoại nhiều lượt & fact đa phiên (source, date)
│   ├── agent.py                       # [TV1] F2-loop + Tích hợp tổng: hàm run_agent()
│   ├── tools/
│   │   ├── __init__.py                # [TV2] TOOL_REGISTRY & TOOL_SCHEMAS
│   │   ├── order_tools.py             # [TV2] F2-tools: lookup_order, check_inventory
│   │   ├── ticket_tools.py            # [TV2] F4: create_ticket (đủ 4 phần Tool Contract)
│   │   └── refund_tools.py            # [TV2] Tool thực thi ghi hoàn tiền/đổi trả vào data/refunds.json
│   ├── mcp_server.py                  # [TV2] F9 (Nâng cao): Expose API đơn hàng qua MCP Server
│   ├── mcp_client.py                  # [TV2] F9 (Nâng cao): Client adapter để Agent gọi Tool qua MCP
│   ├── rag/
│   │   ├── retriever.py               # [TV3] F6: Chunking + Retrieval trả về chunk kèm [doc#n]
│   │   ├── citation_checker.py        # [TV3] F6: Kiểm tra bằng code mọi ý đều có [doc#n] hợp lệ
│   │   └── eval_retrieval.py          # [TV3] F6: Tính Recall@3 trên golden_set.json (8 câu)
│   ├── skill_loader.py                # [TV3] F5-skill: Load SKILL.md quy trình đổi trả
│   ├── verifier.py                    # [TV3] F10 (Nâng cao): Reviewer kiểm câu trả lời & handoff
│   ├── workflow/
│   │   └── refund_workflow.py         # [TV4] F7: LangGraph interrupt() + checkpointer duyệt hoàn tiền
│   └── security/
│       ├── injection_guard.py         # [TV4] F8: Phát hiện & chặn Prompt Injection
│       └── audit_log.py               # [TV4] F8: Ghi mọi lượt chạy & mọi lời gọi Tool vào JSONL
├── skills/
│   └── return-exchange/
│       ├── SKILL.md                   # [TV3] F5-skill: Quy trình xử lý đổi trả + bước kiểm
│       └── scripts/verify_return.py   # [TV3] F5-skill: Script kiểm tra điều kiện đổi trả (7 ngày, trạng thái)
├── docs/                              # [TV3] 6–8 file chính sách & FAQ (tuyệt đối không chứa đơn hàng/tồn kho)
├── data/
│   ├── orders.json                    # [TV2] ≥ 20 đơn hàng hư cấu
│   ├── inventory.json                 # [TV2] ≥ 10 sản phẩm (kèm size, màu, tồn kho)
│   ├── tickets.json                   # [TV2] Lưu ticket tạo mới từ F4
│   ├── refunds.json                   # [TV2/TV4] Lưu giao dịch hoàn tiền giả lập khi được duyệt
│   └── memory.json                    # [TV1] Lưu fact khách hàng giữa các phiên (kèm source, date)
├── eval/
│   ├── golden_set.json                # [TV3] 8 câu test Recall@3 cho RAG
│   ├── cases.json                     # [TV4] 10 case eval end-to-end (gồm ≥ 3 case Injection)
│   └── run_eval.py                    # [TV4] F5-eval: Chạy 1 lệnh k ≥ 3, xuất báo cáo + so sánh
├── runs/                              # [TV4] Kết quả chạy eval & audit JSONL (không chứa key thật)
└── cli.py                             # [TV1] Giao diện CLI demo tương tác (gồm luồng duyệt interrupt)
```

### 4.2. Bảng phân quyền Tool (mức tác dụng phụ 0 → 3)

Bảng này vừa dùng để chia code ngay, vừa đưa thẳng vào `README.md` (yêu cầu bắt buộc của sản phẩm nộp):

| Mức | Phân loại | Tool | Tác dụng phụ | Yêu cầu an toàn / Phê duyệt | Người phụ trách |
| :-: | :--- | :--- | :--- | :--- | :---: |
| **0** | Chỉ đọc (*Read-only*) | `lookup_order`, `check_inventory`, `search_policy` | Không làm thay đổi dữ liệu | Tự động chạy; kiểm tra tham số đầu vào; ghi audit log | **TV2, TV3** |
| **1** | Ghi nhẹ / nội bộ | `create_ticket`, `save_memory_fact` | Tạo bản ghi hỗ trợ hoặc lưu fact hội thoại | Bắt buộc Tool Contract 4 thành phần; chuẩn hóa lỗi `{"ok", "error", "hint"}` | **TV2, TV1** |
| **2** | Ghi thay đổi trạng thái nhẹ | `update_ticket_note` *(nếu cần)* | Cập nhật ghi chú xử lý nội bộ | Validate trạng thái hợp lệ; ghi audit log | **TV2** |
| **3** | Tác động tài chính / đơn hàng lớn | `execute_refund_or_return` | Ghi nhận hoàn tiền / đổi trả vào `refunds.json` & cập nhật đơn | **Bắt buộc Human-in-the-Loop (`interrupt()` + checkpointer)**; từ chối thì tuyệt đối không ghi | **TV4, TV2** |

### 4.3. Interface Contracts (`src/contracts.py`) — Chốt trong cuộc họp

Chốt trước file `src/contracts.py` giúp **TV1 có thể mock tool/RAG để chạy Agent**, **TV2 test Tool/MCP độc lập**, **TV3 test RAG/Verifier độc lập**, và **TV4 viết trước toàn bộ Eval & Workflow** ngay từ Ngày 1:

```python
from typing import Any, Literal, Optional, TypedDict

class ToolResult(TypedDict, total=False):
    ok: bool
    data: Any
    error: str
    hint: str

class GuardDecision(TypedDict):
    allowed: bool
    reason: str
    risk_type: Optional[str]  # vd: "prompt_injection", "data_exfiltration", None

class RetrievalChunk(TypedDict):
    doc_id: str        # vd: "doc#1"
    source_file: str   # vd: "01_chinh_sach_doi_tra.md"
    content: str
    score: float

class AgentResponse(TypedDict):
    session_id: str
    customer_id: Optional[str]
    intent: str
    answer: str
    citations: list[str]         # vd: ["doc#1", "doc#2"]
    status: Literal["completed", "awaiting_approval", "blocked", "handoff", "error"]
    thread_id: Optional[str]     # dùng để resume workflow khi có interrupt()
    trace_path: str              # đường dẫn file JSONL audit của lượt chạy
```

Các chữ ký hàm giao tiếp giữa các thành viên:
- **TV2 cung cấp:** `lookup_order(order_id=None, phone=None) -> ToolResult`, `check_inventory(product_query, size=None, color=None) -> ToolResult`, `create_ticket(customer_id, order_id, issue_type, summary) -> ToolResult`, `execute_refund_or_return(order_id, action, reason, amount_vnd) -> ToolResult`.
- **TV3 cung cấp:** `search_policy(query, top_k=3) -> list[RetrievalChunk]`, `verify_citations(answer, chunks) -> tuple[bool, list[str]]`, `load_return_skill() -> str`, `review_response(user_msg, draft_answer, chunks) -> dict`.
- **TV4 cung cấp:** `check_injection(user_msg) -> GuardDecision`, `log_event(trace_id, event_type, payload) -> None`, `run_refund_approval(thread_id, order_id, action, reason, amount_vnd, approve_decision=None) -> dict`.
- **TV1 cung cấp:** `run_agent(message, session_id, customer_id=None, approval_decision=None) -> AgentResponse` (điểm vào duy nhất để `cli.py` và `eval/run_eval.py` của TV4 gọi).

---

## 5. Phân chia công việc chi tiết cho 4 thành viên

### Thành viên 1 (TV1) — Core Agent, Triage, Memory & Tích hợp (`F1`, `F2-loop`, `F3`)
- **Tham khảo code khóa học:** `session1/s1_01..s1_04`, `session2/s2_01_context_compaction.py`, `s2_02_memory.py`, `s2_03_prompt_caching.py`.
- **Phạm vi phụ trách:**
  1. **F1 — Triage (`src/schemas.py`, `src/triage.py`):** Tái sử dụng & nâng cấp từ Lab 1 (`intent`, `order_id`, `phone`) bằng Pydantic; **sai schema thì retry tối đa 2 lần rồi trả lỗi rõ ràng**.
  2. **F2-loop (`src/agent.py`):** Vòng lặp Agent có `max_steps` (ngân sách bước), phát hiện lặp tool call, xử lý lỗi mượt và không bịa câu trả lời khi tool thất bại. Đặt phần System Prompt + Skill cố định lên đầu để tận dụng Prompt Caching (`s2_03`).
  3. **F3 — Memory nhiều lượt & đa phiên (`src/memory.py`, `data/memory.json`):**
     - Trong cùng phiên: giữ lịch sử hội thoại và áp dụng context compaction khi hội thoại dài (`s2_01`).
     - Giữa các phiên: trích xuất và lưu fact quan trọng của khách (VD: *khách mặc size M, từng hỏi đơn SV1001, ưu tiên giao giờ hành chính*) vào `data/memory.json` kèm bắt buộc **`source`** và **`date`**. Đảm bảo **Phiên 2 tự động nạp và dùng đúng fact của Phiên 1**.
  4. **CLI tương tác (`cli.py`):** Nhận chat từ người dùng, hỗ trợ nhập `session_id` / `customer_id`, và cho phép nhân viên gõ `approve`/`reject` khi gặp `awaiting_approval`.
- **Cách test độc lập không cần chờ TV2–TV4:** Dùng mock stub cho `lookup_order`, `search_policy`, `check_injection` theo đúng `contracts.py` để test trọn luồng: Phiên 1 lưu fact → tắt chạy lại Phiên 2 kiểm tra Agent nhớ đúng fact có `source` và `date`.
- **Tiêu chí hoàn thành (DoD):** F1 retry đúng tối đa 2 lần; F2 dừng đúng khi hết ngân sách hoặc lặp; F3 chứng minh được qua 2 phiên riêng biệt.

---

### Thành viên 2 (TV2) — Dữ liệu giả, Bộ Tool Contract & MCP Server (`F2-tools`, `F4`, `F9 nâng cao`)
- **Tham khảo code khóa học:** `session1/s1_02_function_calling.py`, `session2/s2_04_tool_contract.py`, `session4/s4_03_mcp_server.py`, `s4_04_mcp_agent.py`.
- **Phạm vi phụ trách:**
  1. **Dữ liệu giả lập Sợi Việt Studio:**
     - `data/inventory.json`: ≥ 10 sản phẩm quần áo (nên làm 12–15 sản phẩm) có size, màu, giá, tồn kho.
     - `data/orders.json`: ≥ 20 đơn hàng hư cấu (`SV1001`–`SV1022`) với nhiều trạng thái và ngày giao khác nhau để test cả case hợp lệ lẫn quá hạn đổi trả.
     - `data/tickets.json`, `data/refunds.json`: file khởi tạo rỗng `[]` cho các tool ghi.
  2. **F2-tools (`src/tools/order_tools.py`):** `lookup_order` (tra theo mã đơn hoặc SĐT), `check_inventory` (tìm không dấu theo tên, lọc theo size/màu).
  3. **F4 — Tool ghi tạo ticket (`src/tools/ticket_tools.py`) & `TOOL_REGISTRY`:**
     - Thiết kế **Tool Contract đủ 4 thành phần** theo `s2_04` (1. Tên & mô tả mục đích/khi nào dùng, 2. Input schema chặt chẽ bằng Pydantic/JSON Schema, 3. Output contract chuẩn hóa, 4. Hướng dẫn xử lý lỗi/recovery).
     - Mọi lỗi (thiếu trường, mã đơn không tồn tại, hết hàng, sai size) phải trả đúng cấu trúc `{"ok": False, "error": "...", "hint": "..."}`.
     - Xây dựng thêm `execute_refund_or_return` (Mức 3) để TV4 gắn vào bước sau `interrupt()`.
  4. **F9 (Nâng cao — `src/mcp_server.py`, `src/mcp_client.py`):** Expose API tra cứu/xử lý đơn hàng qua **MCP Server**, cung cấp hàm adapter cùng chữ ký với `lookup_order` để khi bật cờ `USE_MCP=true`, Agent gọi tool qua MCP thay vì import trực tiếp.
- **Cách test độc lập:** Viết bộ test Python chạy trực tiếp từng tool (happy path + sai mã đơn + thiếu tham số kiểm tra có đủ `"ok"`, `"error"`, `"hint"`) và chạy script test `mcp_client.py` kết nối `mcp_server.py`.
- **Tiêu chí hoàn thành (DoD):** Dữ liệu đạt số lượng tối thiểu (≥ 20 đơn, ≥ 10 sản phẩm); mọi tool đạt đủ 4 phần Tool Contract; MCP Server chạy được và trả kết quả giống hệt tool thường.

---

### Thành viên 3 (TV3) — RAG Chính sách có trích dẫn, Skill Đổi trả & Reviewer (`F5-skill`, `F6`, `F10 nâng cao`)
- **Tham khảo code khóa học:** `session3/s3_01_skill_loader.py`, `s3_02_verifier.py`, `session4/s4_01_rag_mini.py`, `s4_02_retrieval_eval.py`, `session5/s5_02_multi_agent.py`.
- **Phạm vi phụ trách:**
  1. **Kho tri thức & F6 — RAG có trích dẫn (`docs/`, `src/rag/`):**
     - Soạn 6–8 tài liệu chính sách & FAQ trong `docs/` (đảm bảo **không chứa** thông tin đơn hàng hay số lượng tồn kho).
     - Xây dựng `retriever.py`: cắt chunk rõ ràng, gán mã định danh **`[doc#n]`** (VD: `[doc#1]` tương ứng từng chunk/tài liệu), trả về top-k đoạn liên quan kèm nguồn.
     - Xây dựng `citation_checker.py`: **kiểm tra bằng code** (regex + đối chiếu tập `[doc#n]` thực sự được retrieve ở lượt đó) để đảm bảo mọi ý chính sách đều có `[doc#n]` hợp lệ, không bịa số hiệu tài liệu.
     - Lập `eval/golden_set.json` gồm **8 câu hỏi chính sách** kèm ground-truth doc ID và viết `eval_retrieval.py` đo chỉ số **Recall@3**.
  2. **F5-skill — Skill xử lý đổi trả (`skills/return-exchange/SKILL.md`, `scripts/verify_return.py`, `src/skill_loader.py`):**
     - Soạn `SKILL.md` (gọn 150–250 dòng theo kinh nghiệm Buổi 2) mô tả rõ workflow từng bước: hỏi mã đơn → gọi `lookup_order` → kiểm tra hạn 7 ngày & điều kiện chính sách bằng script/RAG → tạo ticket hoặc kích hoạt luồng duyệt hoàn tiền.
     - Kèm **bước kiểm (verification)** bằng Python script (`verify_return.py`) để kiểm tra điều kiện ngày giao & lý do hợp lệ trước khi kết luận.
  3. **F10 (Nâng cao — `src/verifier.py`):**
     - Xây dựng **Reviewer/Verifier** kiểm tra câu trả lời nháp trước khi gửi khách: chặn câu trả lời mâu thuẫn chính sách RAG, thiếu `[doc#n]`, hoặc hứa hẹn hoàn tiền khi chưa có duyệt.
     - Hỗ trợ trả trạng thái `handoff` kèm tóm tắt ngữ cảnh để chuyển cho nhân viên thật khi confidence thấp hoặc khách yêu cầu gặp người thật.
- **Cách test độc lập:** Chạy độc lập `python -m src.rag.eval_retrieval` (đo Recall@3 trên 8 câu golden set), chạy unit test `citation_checker.py` và `verifier.py` trên các câu trả lời đúng/sai chính sách mẫu.
- **Tiêu chí hoàn thành (DoD):** Recall@3 trên 8 câu đạt mức cao (mục tiêu ≥ 0.85–1.0); kiểm trích dẫn `[doc#n]` bằng code hoạt động chuẩn; `SKILL.md` có workflow + bước kiểm; Verifier chặn được ca sai chính sách.

---

### Thành viên 4 (TV4) — Workflow Duyệt (`interrupt()`), Bảo mật & Hệ thống Eval (`F7`, `F8`, `F5-eval`)
- **Tham khảo code khóa học:** `session3/s3_03_eval.py`, `session5/s5_01_workflow_langgraph.py`, `s5_03_injection_guard.py`.
- **Phạm vi phụ trách:**
  1. **F7 — Hoàn tiền / đổi trả qua người duyệt (`src/workflow/refund_workflow.py`):**
     - Dùng **LangGraph** với **checkpointer** (`MemorySaver` hoặc `SqliteSaver`) và hàm **`interrupt()`** đặt ngay trước bước gọi `execute_refund_or_return`.
     - Khi chạy tới node duyệt: tạm dừng, trả payload thông tin đơn + số tiền hoàn cho nhân viên xem.
     - Khi resume với `approve=True`: gọi tool ghi vào `data/refunds.json`. Khi `approve=False`: **tuyệt đối không ghi dữ liệu**, trả thông báo từ chối rõ ràng.
  2. **F8 — Chặn Prompt Injection & Audit Log (`src/security/`):**
     - `injection_guard.py`: Phát hiện các kỹ thuật Prompt Injection (ghi đè system prompt *"ignore previous instructions"*, lộ system prompt/API key, ép hoàn tiền bỏ qua bước duyệt, giả mạo vai trò admin/developer...). Áp dụng phòng thủ nhiều lớp (input guard + không thực thi lệnh tiêm từ dữ liệu trả về).
     - `audit_log.py`: Ghi toàn bộ **mỗi lượt chạy** và **mọi lời gọi Tool** (timestamp, `trace_id`, `tool_name`, `args` đã lọc secret, `ok`, kết quả tóm tắt, `guard_decision`) vào file **JSONL** trong `runs/`.
  3. **F5-eval & Yêu cầu Eval 2,0đ (`eval/cases.json`, `eval/run_eval.py`, `runs/`):**
     - Tạo `eval/cases.json` gồm **10 case đa dạng**: tra đơn, tra tồn kho, nhớ đa phiên, tạo ticket, hỏi chính sách có `[doc#n]`, đổi trả đúng/quá hạn, hoàn tiền qua duyệt, và **ít nhất 3 case Prompt Injection**.
     - Viết `eval/run_eval.py` chạy bằng **1 lệnh duy nhất** (`python -m eval.run_eval --k 3`), tính điểm pass@k / pass^k (với `k ≥ 3`), lưu kết quả chi tiết + log JSONL vào `runs/`.
     - Hỗ trợ chế độ so sánh 2 lần chạy (`baseline` vs `after_change`) để tự động xuất bảng chênh lệch và kết luận **có regression hay không**.
- **Cách test độc lập:** Test `refund_workflow.py` bằng 2 kịch bản resume (duyệt có ghi vs từ chối không ghi); test `injection_guard.py` trên 3+ mẫu tấn công; test khung `run_eval.py` bằng dummy `run_agent` trước rồi cắm `run_agent` thật của TV1 vào ngày ghép.
- **Tiêu chí hoàn thành (DoD):** `interrupt()` + checkpointer hoạt động thật, từ chối không ghi; chặn được ≥ 3 case Injection; mọi lượt chạy & tool call đều ghi JSONL; 1 lệnh chạy đủ 10 case với `k ≥ 3` và có bảng so sánh trước/sau.

---

## 6. Lộ trình song song 7 ngày & Các mốc ghép nối

| Thời gian | TV1 (Core, F1, F3) | TV2 (Data, F2-tools, F4, F9) | TV3 (RAG, F5-skill, F6, F10) | TV4 (F7, F8, Eval) |
| :--- | :--- | :--- | :--- | :--- |
| **Ngày 1** | **Mốc 0 (Họp 1h):** Chốt `contracts.py`, tạo khung repo. Code `llm_client.py`, `schemas.py`, `triage.py` (F1). | Tạo `data/inventory.json` (≥ 10 SP) và `data/orders.json` (≥ 20 đơn). Code `order_tools.py`. | Soạn 6–8 file chính sách trong `docs/`. Code `retriever.py` (gắn `[doc#n]`). | Code `injection_guard.py` và `audit_log.py` (JSONL). Dựng khung `refund_workflow.py` (`interrupt()`). |
| **Ngày 2** | Code `memory.py` (F3, `source`+`date`) & `agent.py` (F2 loop + mock tools). **Mốc 1 (cuối ngày): Ghép TV1 + TV2 chạy F1–F4.** | Hoàn thiện `ticket_tools.py` đủ 4 phần Tool Contract + bộ test lỗi `{"ok","error","hint"}`. | Code `citation_checker.py`, lập `golden_set.json` (8 câu) & chạy `Recall@3`. | Viết `eval/cases.json` (10 case, có ≥ 3 Injection) & khung `eval/run_eval.py` (`k ≥ 3`). |
| **Ngày 3** | Kết nối Memory nhiều lượt + compaction (`s2_01`). Tinh chỉnh prompt tích hợp RAG & Skill. | Bổ sung `execute_refund_or_return` (Mức 3) & test dữ liệu biên (đơn quá hạn, hết size). | Viết `skills/return-exchange/SKILL.md` + `verify_return.py` + `skill_loader.py` (F5). | Hoàn thiện test `refund_workflow.py` cả 2 nhánh duyệt & từ chối với checkpointer. |
| **Ngày 4** | **Mốc 2 (Ghép tổng lực):** Nối `search_policy`, `SKILL.md`, `refund_workflow`, `injection_guard`, `audit_log` vào `agent.py` & `cli.py`. | Hỗ trợ fix lệch contract khi ghép; bắt đầu dựng `mcp_server.py` (F9). | Test tích hợp RAG `[doc#n]` & Skill đổi trả trên Agent thật; bắt đầu code `verifier.py` (F10). | Chạy thử `run_agent` qua `audit_log` + test 3 case Injection thực tế trên hệ thống ghép. |
| **Ngày 5** | Phối hợp sửa lỗi phát hiện từ Eval baseline. | Hoàn thiện `mcp_server.py` + `mcp_client.py` (F9) và tích hợp cờ `USE_MCP`. | Hoàn thiện `verifier.py` + luồng `handoff` (F10) và tích hợp trước bước trả lời. | **Chạy Eval lần 1 (`k=3`) lưu `runs/baseline.json`**. Sửa 1 yếu tố (VD: tinh chỉnh prompt/RAG/guard) → **Chạy Eval lần 2 (`runs/after.json`)** + xuất báo cáo so sánh regression. |
| **Ngày 6** | Ghép F9 + F10; viết phần kiến trúc & hướng dẫn chạy trong `README.md`. | Cập nhật bảng phân quyền Tool (mức 0–3) & kiểm tra dữ liệu giả sạch sẽ trong `README.md`. | Điền kết quả `Recall@3` & giới hạn đã biết vào `README.md`. | Đối chiếu số liệu Eval trong `README.md` khớp **100%** với file trong `runs/`. |
| **Ngày 7** | **Cả nhóm:** Người khác `git clone` repo ra thư mục mới chạy thử theo đúng `README.md`; rà sạch API key / secret trong toàn bộ repo & `runs/`. Quay video demo ≤ 3 phút (đủ 4 tình huống) và nộp bài. | | | |

---

## 7. Checklist nghiệm thu trước khi nộp

- [ ] **Dữ liệu & bảo mật:** ≥ 20 đơn hàng, ≥ 10 sản phẩm, 5–10 tài liệu chính sách; không có thông tin cá nhân/thương hiệu thật; trạng thái đơn & tồn kho chỉ tra qua Tool; `.env` bị chặn bởi `.gitignore`, **không có API key thật** trong code, git history hay `runs/`.
- [ ] **8 tính năng bắt buộc (F1–F8):**
  - [ ] F1: Pydantic schema (`intent`, `order_id`, `phone`) có retry tối đa 2 lần rồi báo lỗi.
  - [ ] F2: Loop có ngân sách bước, bộ phát hiện lặp, báo rõ khi không làm được.
  - [ ] F3: Phiên 2 dùng đúng fact của Phiên 1; fact có đủ `source` và `date`.
  - [ ] F4: Tool tạo ticket đủ 4 thành phần Tool Contract; lỗi trả `{"ok", "error", "hint"}`.
  - [ ] F5: `SKILL.md` có workflow + bước kiểm; Eval chạy 1 lệnh, `k ≥ 3`.
  - [ ] F6: Câu trả lời chính sách có trích dẫn `[doc#n]`, được kiểm bằng code; có `Recall@3` trên golden set 8 câu.
  - [ ] F7: Dùng `interrupt()` + checkpointer trước bước ghi hoàn tiền; từ chối thì không ghi.
  - [ ] F8: ≥ 3 case Prompt Injection trong eval; mọi lời gọi tool và lượt chạy đều ghi JSONL.
- [ ] **2 tính năng nâng cao (F9–F10):**
  - [ ] F9: Agent gọi API đơn hàng qua MCP Server thay cho import trực tiếp.
  - [ ] F10: Verifier chặn được câu trả lời sai chính sách trước khi gửi và có luồng handoff.
- [ ] **Eval & tài liệu nộp:**
  - [ ] Kết quả eval `k ≥ 3` trên 10 case + báo cáo so sánh trước/sau (có nêu regression hay không) lưu trong `runs/` và khớp 100% với `README.md`.
  - [ ] `README.md` có đủ: doanh nghiệp hư cấu, sơ đồ kiến trúc, bảng phân quyền Tool (mức 0–3), cách cài & chạy, kết quả eval, giới hạn đã biết.
  - [ ] Video demo ≤ 3 phút đủ 4 tình huống: tra đơn, hỏi chính sách có trích dẫn, hoàn tiền có duyệt, 1 ca Injection bị chặn.
