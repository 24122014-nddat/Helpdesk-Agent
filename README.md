# Helpdesk Agent — Shop Thời Trang Sợi Việt Studio (Mẫu Khung Nhóm 4 Thành Viên)

Hệ thống **Helpdesk Agent** hỗ trợ chăm sóc khách hàng đa tính năng (phân loại ý định có schema, tra cứu đơn hàng/tồn kho qua Tool hoặc MCP, nhớ hội thoại nhiều lượt & đa phiên, trả lời chính sách có trích dẫn RAG, quy trình đổi trả theo Skill, duyệt hoàn tiền qua `interrupt()`, chống Prompt Injection và audit log JSONL).

> **Lưu ý sau cuộc họp nhóm:** Nếu nhóm đổi sang doanh nghiệp hư cấu khác, chỉ cần cập nhật phần mô tả bên dưới cùng dữ liệu trong `data/`, `docs/`, `skills/` và `eval/cases.json`; toàn bộ kiến trúc và `src/contracts.py` giữ nguyên.

---

## 1. Doanh nghiệp hư cấu (mẫu)

- **Tên doanh nghiệp:** **Sợi Việt Studio** *(shop quần áo ứng dụng hư cấu, không trùng thương hiệu thật)*
- **Sản phẩm:** Áo thun, sơ mi linen, quần jean/kaki, chân váy midi, áo khoác gió (đủ size `S`, `M`, `L`, `XL`, nhiều màu sắc).
- **Quy tắc dữ liệu:**
  - `data/orders.json`: tối thiểu **20** đơn hàng hư cấu (SĐT & tên giả lập).
  - `data/inventory.json`: tối thiểu **10** sản phẩm quần áo.
  - `docs/`: **5–10** tài liệu chính sách & FAQ (tuyệt đối **không** đưa trạng thái đơn hàng hay tồn kho vào kho RAG).
  - Hoàn tiền/đổi trả chỉ ghi vào `data/refunds.json` sau khi nhân viên duyệt, **không** thực hiện giao dịch thật.

---

## 2. Sơ đồ kiến trúc

```text
Tin nhắn khách hàng
   │
   ▼
[1] Injection Guard (F8) ──(Blocked)──► Ghi Audit Log JSONL ──► Trả thông báo từ chối
   │ (Allowed)
   ▼
[2] Intent Triage Pydantic (F1: retry <= 2)
   │
   ▼
[3] Core Agent Loop + Budget + Loop Detector (F2) ◄──► Memory đa phiên (F3: source, date)
   │     ├── Tool mức 0–1 (F2, F4, F9 MCP): lookup_order, check_inventory, create_ticket
   │     ├── RAG Chính sách + Citation Checker [doc#n] (F6)
   │     └── Skill đổi trả + Script kiểm tra (F5)
   │
   ├──(Nếu cần hoàn tiền/đổi trả mức 3)──► [4] LangGraph interrupt() + Checkpointer (F7)
   │                                            └── Duyệt: ghi refunds.json | Từ chối: không ghi
   ▼
[5] Reviewer / Verifier + Handoff (F10)
   │
   ▼
[6] Audit Log JSONL (runs/) ──► Phản hồi khách hàng
```

---

## 3. Bảng phân quyền Tool (mức tác dụng phụ 0 → 3)

| Mức | Phân loại | Tool | Tác dụng phụ | Cơ chế kiểm soát | Phụ trách |
| :-: | :--- | :--- | :--- | :--- | :---: |
| **0** | Chỉ đọc | `lookup_order`, `check_inventory`, `search_policy` | Không thay đổi dữ liệu | Tự động chạy; validate input; ghi JSONL | TV2, TV3 |
| **1** | Ghi nhẹ / nội bộ | `create_ticket`, `save_customer_fact` | Tạo ticket / lưu fact khách | Đủ 4 phần Tool Contract; lỗi trả `{"ok","error","hint"}` | TV2, TV1 |
| **2** | Cập nhật trạng thái nhẹ | `update_ticket_note` *(tùy chọn, chưa làm)* | Cập nhật ghi chú nội bộ | Kiểm tra trạng thái hợp lệ; ghi JSONL | TV2 |
| **3** | Tác động tài chính/đơn hàng lớn | `execute_refund_or_return` | Ghi hoàn tiền vào `data/refunds.json` | **Bắt buộc Human-in-the-Loop (`interrupt()`)**; từ chối thì không ghi; model gọi trực tiếp sẽ bị chặn | TV4, TV2 |

Model chỉ nhìn thấy tool mức 0–1. Hàm `execute_refund_or_return` còn tự kiểm tra lại trạng thái đơn, hạn 7 ngày, số tiền và giao dịch trùng sau khi nhân viên duyệt.

---

## 4. Cài đặt & Chạy thử (dành cho thành viên mới clone)

1. Clone repo và tạo môi trường ảo:
   ```bash
   git clone https://github.com/24122014-nddat/Helpdesk-Agent.git
   cd Helpdesk-Agent
   python -m venv .venv
   # Windows PowerShell: .venv\Scripts\Activate.ps1
   # macOS/Linux: source .venv/bin/activate
   pip install -r requirements.txt
   ```

2. Tạo `.env` từ `.env.example` và điền `FITAI_API_KEY` (không bao giờ commit `.env`):
   ```bash
   cp .env.example .env
   ```

3. Kiểm tra khung code chạy sạch ngay sau khi clone:
   ```bash
   python tests/test_scaffold.py
   ```

4. Chạy CLI / Eval (sau khi hoàn thiện các module):
   ```bash
   python cli.py
   python -m eval.run_eval --k 3
   ```

---

### Gọi tool qua MCP Server (F9)

Đặt `USE_MCP=true` trong `.env` để agent gọi `lookup_order` qua MCP Server thay vì import trực tiếp. Agent tự khởi động server, không cần mở thêm terminal. Lần gọi đầu mất vài giây, các lần sau gần như tức thì.

```bash
python -m src.mcp_client SV1001      # thử nhanh: liệt kê tool trên server và tra một đơn
```

### Chạy trên bản sao dữ liệu

Tool ghi vào `data/tickets.json` và `data/refunds.json`. Đặt biến môi trường `HELPDESK_DATA_DIR` trỏ tới một bản sao của `data/` khi chạy test, eval hoặc tập demo để giữ dữ liệu gốc sạch.

---

## 5. Quy ước làm việc song song trên Git (4 thành viên)

| Thành viên | Nhánh Git đề xuất | Module / Thư mục sở hữu chính | Tính năng |
| :---: | :--- | :--- | :--- |
| **TV1** | `feat/tv1-core` | `src/schemas.py`, `src/triage.py`, `src/memory.py`, `src/agent.py`, `cli.py`, `data/memory.json` | F1, F2-loop, F3 |
| **TV2** | `feat/tv2-tools-mcp` | `src/tools/`, `src/mcp_server.py`, `src/mcp_client.py`, `data/orders.json`, `data/inventory.json`, `data/tickets.json`, `data/refunds.json` | F2-tools, F4, F9 |
| **TV3** | `feat/tv3-rag-skill-verifier` | `docs/`, `skills/`, `src/rag/`, `src/skill_loader.py`, `src/verifier.py`, `eval/golden_set.json` | F5-skill, F6, F10 |
| **TV4** | `feat/tv4-workflow-security-eval` | `src/workflow/`, `src/security/`, `eval/cases.json`, `eval/run_eval.py`, `runs/` | F7, F8, F5-eval |

---

## 6. Kết quả Eval *(Cập nhật khớp 100% với `runs/` trước khi nộp)*

- *Chờ chạy baseline và after-change (`k ≥ 3`) vào Ngày 5.*

## 7. Giới hạn đã biết *(Cập nhật vào Ngày 6)*

- *Sẽ tổng hợp sau khi hoàn tất tích hợp và đánh giá.*
