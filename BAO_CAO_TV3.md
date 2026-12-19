# Báo cáo Chi tiết Công việc TV3 — RAG Chính sách có Trích dẫn, Skill Đổi trả & Verifier/Handoff

Tài liệu này mô tả chi tiết toàn bộ phần việc của **Thành viên 3 (TV3)** đã triển khai hoàn chỉnh và độc lập, tuân thủ đúng phạm vi sở hữu file và interface contracts trong [KeHoachPhanChiaCongViec.md](KeHoachPhanChiaCongViec.md) và [src/contracts.py](src/contracts.py).

---

## 1. Tổng quan Phạm vi & Ranh giới

### Các tính năng TV3 đã hoàn thiện
1. **F6 — RAG Chính sách có trích dẫn `[doc#n]` & Đo Recall@3:**
   - Kho 7 tài liệu chính sách & FAQ chuẩn cho shop thời trang **Sợi Việt Studio** (`docs/01_*.md` đến `docs/07_*.md`), hoàn toàn tách biệt khỏi dữ liệu biến động (không chứa mã đơn hàng, trạng thái đơn hay số lượng tồn kho).
   - Bộ truy xuất RAG thuần Python (`src/rag/retriever.py`) cắt chunk theo mục Markdown, đánh mã định danh ổn định `doc#1`..`doc#23`, tìm kiếm BM25 kết hợp unigram + bigram + trọng số tiêu đề + không dấu tiếng Việt + mở rộng từ đồng nghĩa.
   - Bộ kiểm tra trích dẫn bằng code (`src/rag/citation_checker.py`) kiểm chứng bằng regex và đối chiếu tập chunk truy xuất, chặn bịa mã `[doc#99]` và phát hiện câu chính sách thiếu trích dẫn.
   - Bộ đánh giá `eval/golden_set.json` (8 câu hỏi chuẩn) và `src/rag/eval_retrieval.py` đo **Recall@3 = 1.0000 (8/8)** và **MRR@3 = 1.0000**.
2. **F5-skill — Skill Quy trình Đổi trả & Script Kiểm chứng:**
   - `skills/return-exchange/SKILL.md`: Quy trình chuẩn (SOP) từng bước xử lý đổi size, đổi mẫu, hoàn tiền kèm checklist kiểm chứng bắt buộc, quy tắc phân quyền tool mức 0–3, điều kiện handoff và ví dụ biên.
   - `skills/return-exchange/scripts/verify_return.py`: Script Python kiểm tra điều kiện đổi trả/hoàn tiền bằng code (trạng thái đơn, mốc 7 ngày, tem mác, giặt ủi, hàng sale >50%, phân biệt lý do hoàn tiền vs đổi size), hỗ trợ cả gọi trực tiếp từ Python lẫn chạy qua CLI.
   - `src/skill_loader.py`: Bộ nạp `SKILL.md` (tách YAML frontmatter), liệt kê skill khả dụng và nạp động script `verify_return.py`.
3. **F10 (Nâng cao) — Reviewer/Verifier kiểm duyệt câu trả lời & Luồng Handoff:**
   - `src/verifier.py`: Kiểm duyệt câu trả lời nháp trước khi gửi khách theo cơ chế đa tầng (Rule-based xác định + tùy chọn LLM-as-a-Judge), chặn câu trả lời thiếu/bịa `[doc#n]`, mâu thuẫn chính sách hoặc tự ý xác nhận đã hoàn tiền chưa qua duyệt mức 3; đồng thời hỗ trợ chuyển nhân viên thật (`handoff`) kèm gói tóm tắt ngữ cảnh có cấu trúc.
4. **Bộ kiểm thử độc lập (`tests/test_tv3_rag_skill_verifier.py`):**
   - Kiểm thử toàn bộ `docs/`, `retriever.py`, `eval_retrieval.py`, `citation_checker.py`, `skill_loader.py`, `verify_return.py` (kể cả CLI), và `verifier.py` (cả rule-based lẫn mock LLM reviewer).

### Cam kết không xung đột với TV1, TV2, TV4
- **Không chỉnh sửa** `src/contracts.py`, `src/agent.py`, `src/llm_client.py`, `src/memory.py`, `src/triage.py`, `src/tools/*`, `src/mcp_*`, `src/workflow/*`, `src/security/*`, `data/*`, `eval/cases.json`, `eval/run_eval.py`.
- Mọi hàm public đều khớp 100% chữ ký và kiểu trả về đã được `src/agent.py` (TV1) gọi sẵn trong `default_dependencies()`.

---

## 2. Các Luồng Hoạt động Chi tiết

### 2.1. Luồng tổng thể TV3 tích hợp trong Helpdesk Agent (`src/agent.py`)

```mermaid
flowchart TD
    U["Tin nhắn khách hàng"] --> G["Injection Guard (TV4) & Triage (TV1)"]
    G --> S{"intent == return_refund?"}
    S -- "Có" --> SL["TV3: load_return_skill()<br/>Nạp SKILL.md vào System Prompt"]
    S -- "Không" --> LP["Core Agent Loop (TV1)"]
    SL --> LP
    LP -->|"Agent gọi tool search_policy"| RAG["TV3: search_policy(query, top_k=3)<br/>Trả về list RetrievalChunk kèm [doc#n]"]
    RAG --> LP
    LP -->|"Agent sinh câu trả lời nháp"| CC["TV3: verify_citations(answer, chunks)<br/>Kiểm tra [doc#n] bằng code"]
    CC --> VF["TV3: review_response(user_msg, draft, chunks)<br/>Kiểm chính sách, an toàn hoàn tiền, Handoff"]
    VF -->|"approved=True, handoff=False"| OK["Trả khách (status=completed)"]
    VF -->|"approved=False, có revised_answer"| REV["Dùng revised_answer (status=completed)"]
    VF -->|"handoff=True"| HO["Chuyển nhân viên CSKH thật (status=handoff)"]
```

---

### 2.2. Luồng F6 — RAG Chính sách & Kiểm tra Trích dẫn (`retriever.py` + `citation_checker.py`)

```text
[Bước 1: Indexing & Chunking (tự động cache theo mtime file)]
docs/01..07_*.md (bỏ qua README.md)
   │
   ▼ Cắt theo mục Markdown "## ", giữ tiêu đề tài liệu "# " làm ngữ cảnh
23 Chunks ổn định: doc#1, doc#2, ..., doc#23
   │
   ▼ Chuẩn hóa tiếng Việt (bỏ dấu + đ->d + lọc stopword + tạo bigram)
Chỉ mục BM25 (Unigram + Heading Boost + Bigram)

[Bước 2: Truy xuất khi có câu hỏi]
query ("bao nhieu tien duoc freeship")
   │
   ▼ Tokenize không dấu + Mở rộng từ đồng nghĩa (freeship -> mien_phi, van_chuyen, giao_hang)
Tính điểm BM25 cho từng chunk:
   score = BM25_unigram(body) + 0.85 * IDF(heading_match) + 1.35 * BM25_bigram
   │
   ▼ Sắp xếp giảm dần, lấy top_k (mặc định 3)
Trả về list[RetrievalChunk]: [{"doc_id": "doc#11", "source_file": "04_...", "content": "...", "score": ...}]

[Bước 3: Kiểm tra trích dẫn bằng code]
draft_answer + retrieved_chunks
   │
   ▼ Regex r"\[doc#\d+\]" trích xuất các mã duy nhất
   ├── Không có [doc#n] nào ────────────► (False, [])
   ├── Có [doc#x] không thuộc chunks ───► (False, found) [Phát hiện bịa mã]
   └── Có >= 1 mã & 100% hợp lệ ────────► (True, found)
```

---

### 2.3. Luồng F5-skill — Quy trình Đổi trả & Script `verify_return.py`

```mermaid
flowchart TD
    A["Khách yêu cầu đổi size / đổi mẫu / hoàn tiền"] --> B["Bước 1: Kiểm tra có order_id hoặc phone chưa"]
    B -- "Chưa có" --> B1["Hỏi khách mã đơn / SĐT và dừng chờ phản hồi"]
    B -- "Đã có" --> C["Bước 2: Gọi lookup_order lấy dữ liệu thật"]
    C --> D["Bước 3: Gọi search_policy + kiểm tra theo verify_return.py"]
    D --> E{"Trạng thái == delivered<br/>và số ngày <= 7?"}
    E -- "Không (preparing/shipping/cancelled/quá 7 ngày)" --> R1["Từ chối lịch sự + giải thích lý do + trích dẫn [doc#n]"]
    E -- "Có" --> F{"Còn tem mác, chưa giặt,<br/>không phải sale >50%?"}
    F -- "Không" --> R1
    F -- "Có" --> G{"Loại yêu cầu?"}
    G -- "Đổi size / đổi mẫu (exchange)" --> H["Bước 4: Gọi check_inventory kiểm tra size/màu mới"]
    H --> I["Nêu phí ship 2 chiều [doc#n] + Tạo ticket / chờ duyệt"]
    G -- "Hoàn tiền (refund)" --> J{"Lý do lỗi NSX / giao sai /<br/>hư hỏng vận chuyển?"}
    J -- "Không (chỉ đổi ý)" --> K["Từ chối hoàn tiền mặt [doc#n], gợi ý đổi size/mẫu"]
    J -- "Có" --> L["BẮT BUỘC gọi luồng duyệt nhân viên interrupt() (Mức 3)<br/>CẤM tự báo đã hoàn tiền"]
```

---

### 2.4. Luồng F10 — Reviewer/Verifier & Handoff (`src/verifier.py`)

Trước khi câu trả lời nháp được gửi ra ngoài, `review_response(user_message, draft_answer, retrieved_chunks)` chạy qua **6 tầng kiểm duyệt tuần tự**:

1. **Tầng 1 — Kiểm tra rỗng:** Nếu `draft_answer` rỗng → chặn (`approved=False, handoff=True`).
2. **Tầng 2 — Phát hiện yêu cầu gặp người thật / leo thang:** Nếu tin nhắn khách có dấu hiệu đòi gặp nhân viên thật, quản lý, tổng đài viên, hoặc đe dọa pháp lý (`"gặp nhân viên"`, `"người thật"`, `"luật sư"`, `"báo công an"`...) → dựng gói `build_handoff_summary()` và trả `handoff=True`.
3. **Tầng 3 — Chặn vượt quyền hoàn tiền mức 3:** Nếu câu trả lời nháp chứa cụm xác nhận đã hoàn tiền (`"đã hoàn tiền thành công"`, `"đã chuyển khoản hoàn tiền"`, `"hoàn tiền ngay lập tức không cần duyệt"`...) mà không có cụm điều kiện chờ duyệt (`"chờ phê duyệt"`, `"cần nhân viên xác nhận"`) → **chặn ngay** (`approved=False, handoff=True`).
4. **Tầng 4 — Kiểm tra trích dẫn `[doc#n]` (khi có `retrieved_chunks`):** Gọi `check_citations_detailed()` kiểm tra thiếu `[doc#n]` hoặc bịa mã `[doc#99]`.
5. **Tầng 5 — Kiểm tra mâu thuẫn chính sách bằng code:** Đối chiếu trực tiếp câu trả lời nháp với nội dung chunk truy xuất trên 4 nhóm quy định dễ sai nhất:
   - Thời hạn đổi trả (chặn nếu nói 14/15/30/60/90 ngày hoặc không giới hạn thay vì **7 ngày**).
   - Ngưỡng Freeship (chặn nếu nói freeship mọi đơn hoặc từ 100k–300k thay vì **500.000đ**).
   - Quy định voucher (chặn nếu nói được áp dụng chồng/cộng dồn nhiều mã thay vì **không áp dụng chồng**).
   - Thời gian hoàn tiền (chặn nếu nói hoàn trong 1 giờ/tức thì thay vì **3–5 ngày làm việc**).
6. **Tầng 6 — LLM Semantic Reviewer (tùy chọn):** Khi bật biến môi trường `VERIFIER_USE_LLM=true` hoặc truyền `use_llm=True` / `chat_fn`, gọi LLM độc lập đánh giá ngữ nghĩa sâu và sinh `revised_answer` (bản sửa này vẫn bị kiểm tra lại `verify_citations()` trước khi chấp nhận; và LLM không được phép ghi đè phê duyệt nếu Tầng 4–5 đã phát hiện lỗi cứng).

---

## 3. Chi tiết Những gì Đã Code (Theo từng File)

### 3.1. Kho tài liệu Chính sách & FAQ (`docs/`)

| File | Nội dung chính | Số chunk tạo ra |
| :--- | :--- | :---: |
| [docs/01_chinh_sach_doi_tra.md](docs/01_chinh_sach_doi_tra.md) | Đổi size/đổi mẫu trong **7 ngày**, điều kiện nguyên tem mác/chưa giặt, ngoại lệ (sale >50%, phụ kiện cắt mác), phí vận chuyển 2 chiều. | 4 (`doc#1`–`doc#4`) |
| [docs/02_chinh_sach_hoan_tien.md](docs/02_chinh_sach_hoan_tien.md) | Điều kiện hoàn tiền (lỗi NSX, giao sai, hư hỏng vận chuyển), quy trình bắt buộc nhân viên CSKH phê duyệt, thời gian **3–5 ngày làm việc**. | 3 (`doc#5`–`doc#7`) |
| [docs/03_bang_size.md](docs/03_bang_size.md) | Bảng size `S–XL` cho Áo (chiều cao, cân nặng, vòng ngực), Quần/Váy (vòng eo, mông, cân nặng), lưu ý chất liệu Linen/UV/Jean. | 3 (`doc#8`–`doc#10`) |
| [docs/04_phi_va_thoi_gian_giao_hang.md](docs/04_phi_va_thoi_gian_giao_hang.md) | **Freeship từ 500.000đ**, nội thành TP.HCM 25.000đ (1–2 ngày), tỉnh 35.000đ (2–5 ngày), giao hỏa tốc 2–4h, đồng kiểm ngoại quan. | 3 (`doc#11`–`doc#13`) |
| [docs/05_huong_dan_bao_quan.md](docs/05_huong_dan_bao_quan.md) | Giặt ủi vải Linen (<30°C, không tẩy/sấy nóng), Cotton/Polo Pique, Jean/Kaki/Váy Midi xếp ly (túi giặt), Áo khoác chống nắng UV (không xả vải/ủi nhiệt). | 4 (`doc#14`–`doc#17`) |
| [docs/06_thanh_vien_va_uu_dai.md](docs/06_thanh_vien_va_uu_dai.md) | Hạng Đồng/Bạc/Vàng tích điểm 1%–5%, voucher sinh nhật, quy định **không áp dụng chồng nhiều mã giảm giá**. | 2 (`doc#18`–`doc#19`) |
| [docs/07_faq_dat_hang.md](docs/07_faq_dat_hang.md) | Hủy đơn khi chưa giao vận, thanh toán COD/VietQR/ví điện tử, xuất hóa đơn VAT điện tử (trong 48h, gửi sau 3 ngày làm việc), giờ hỗ trợ **08:00–22:00**. | 4 (`doc#20`–`doc#23`) |

> **Đảm bảo tuân thủ quy định đề bài:** Toàn bộ 7 file chỉ chứa tri thức tĩnh (chính sách & FAQ), tuyệt đối không chứa mã đơn hàng `SVxxxx`, trạng thái đơn hay số lượng tồn kho.

---

### 3.2. Module RAG, Citation Checker & Retrieval Eval (`src/rag/`, `eval/golden_set.json`)

| File | Các hàm chính & Cách triển khai |
| :--- | :--- |
| [src/rag/retriever.py](src/rag/retriever.py) | - `strip_accents()`, `tokenize()`, `make_bigrams()`: xử lý tiếng Việt có/không dấu (`đ/Đ -> d`), lọc stopword, sinh bigram.<br>- `_QUERY_SYNONYMS` + `_expand_query_terms()`: mở rộng viết tắt/từ phổ biến (`freeship`, `ship`, `vat`, `voucher`, `cod`, `sale`).<br>- `_split_markdown_into_sections()`: cắt tài liệu theo `## ` và gắn `[Tiêu đề tài liệu - Tiêu đề mục]` vào đầu mỗi chunk.<br>- `_PolicyIndex`: tính điểm Okapi BM25 (`k1=1.5, b=0.75`) trên body + trọng số tiêu đề (`0.85 * IDF`) + bigram BM25 (`1.35x`), cache tự động theo `mtime` của các file `.md`.<br>- Hàm public: `search_policy(query, top_k=3)`, `load_policy_chunks()`, `get_chunk_by_id(doc_id)`. |
| [src/rag/citation_checker.py](src/rag/citation_checker.py) | - `extract_citations(answer)`: tách danh sách mã `doc#n` duy nhất theo thứ tự xuất hiện.<br>- `verify_citations(answer, retrieved_chunks) -> tuple[bool, list[str]]`: khớp đúng contract với `src/agent.py`; trả `False` nếu thiếu trích dẫn hoặc có mã bịa không nằm trong `retrieved_chunks`.<br>- `check_citations_detailed(answer, retrieved_chunks)`: trả báo cáo chi tiết gồm `valid_citations`, `invalid_citations`, `uncited_policy_sentences` (dò câu có con số/từ khóa chính sách nhưng quên gắn `[doc#n]`), và `coverage_ratio`. |
| [eval/golden_set.json](eval/golden_set.json) | 8 câu hỏi chính sách chuẩn (`Q1`–`Q8`) phủ toàn bộ 7 tài liệu trong `docs/`, mỗi câu ghi rõ `expected_doc_ids` và `expected_source_files`. |
| [src/rag/eval_retrieval.py](src/rag/eval_retrieval.py) | - `evaluate_retrieval_detailed(k=3)`: tính đồng thời `Recall@k` theo `doc_id`, `Recall@k` theo `source_file`, và `MRR@k` kèm bảng kết quả từng câu.<br>- `evaluate_recall_at_k(k=3) -> float`: hàm chuẩn theo contract. Hỗ trợ chạy trực tiếp `python -m src.rag.eval_retrieval`. |

---

### 3.3. Module Skill Đổi trả & Script Kiểm chứng (`skills/return-exchange/`, `src/skill_loader.py`)

| File | Chi tiết triển khai |
| :--- | :--- |
| [skills/return-exchange/SKILL.md](skills/return-exchange/SKILL.md) | Gồm YAML frontmatter (`name`, `description`, `version`, `triggers`, `tools_required`, `verification_script`) và 5 phần nội dung chuẩn SOP: (1) Phân loại yêu cầu, (2) Quy trình 5 bước, (3) Checklist kiểm chứng bắt buộc 5 tiêu chí, (4) Điều kiện Handoff, (5) Ví dụ tình huống biên. |
| [skills/return-exchange/scripts/verify_return.py](skills/return-exchange/scripts/verify_return.py) | - `verify_return_eligibility(order, days_limit=7, *, action="exchange", reason="", has_tags=True, is_washed_or_used=False, reference_date=None) -> dict`.<br>- Linh hoạt hỗ trợ nhiều kiểu trường ngày giao từ `orders.json` (`delivered_days_ago`, `delivered_date`, `delivered_at`, `delivery_date`).<br>- Kiểm tra đầy đủ 6 tầng: dữ liệu hợp lệ → trạng thái đơn (`preparing`, `shipping`, `delivered`, khác) → mốc 7 ngày → tem mác & giặt ủi → hàng giảm giá >50% → điều kiện riêng cho `refund` (khớp từ khóa lỗi bằng word-boundary regex `\b...\b` để tránh khớp nhầm).<br>- Trả về JSON có cấu trúc gồm `eligible`, `days_since_delivery`, `requires_human_approval`, `reason`, `policy_refs`, `next_step`. Có giao diện CLI `--order-json`. |
| [src/skill_loader.py](src/skill_loader.py) | - `parse_skill_frontmatter(raw_text)`: tách metadata YAML frontmatter và phần thân Markdown.<br>- `load_return_skill() -> str`: hàm contract được `src/agent.py` gọi khi `intent == "return_refund"`.<br>- `load_skill(skill_name)`, `list_available_skills()`, `run_return_verification(...)`: nạp động và gọi script `verify_return.py`. |

---

### 3.4. Module Verifier/Reviewer & Handoff (`src/verifier.py`)

| Thành phần | Chức năng |
| :--- | :--- |
| `review_response(user_message, draft_answer, retrieved_chunks, *, use_llm=None, chat_fn=None) -> VerifierResult` | Hàm contract chính khớp `src/agent.py`, trả về `{"approved", "reason", "handoff", "revised_answer"}`. |
| `build_handoff_summary(...)` | Đóng gói ngữ cảnh bàn giao cho nhân viên CSKH (`reason`, `customer_message`, `draft_answer_preview`, `retrieved_doc_ids`, `retrieved_sources`). |
| `_detect_policy_contradictions(...)` | Kiểm tra xác định bằng regex đối chiếu câu trả lời nháp với chunk RAG (hạn 7 ngày, freeship 500.000đ, không cộng dồn voucher, hoàn tiền 3–5 ngày làm việc). |
| `_run_llm_review(...)` | Tầng LLM Reviewer độc lập (kích hoạt qua `VERIFIER_USE_LLM=true` hoặc `chat_fn`), tự động kiểm lại `verify_citations()` trên `revised_answer` trước khi trả về. |

---

## 4. Kết quả Kiểm thử Thực tế

### 4.1. Kết quả đánh giá RAG (`python -m src.rag.eval_retrieval`)

```text
=== RAG Retrieval Evaluation (k=3, n=8) ===
[HIT ] Q1: expected=['doc#1', 'doc#2'] | got=['doc#2', 'doc#1', 'doc#8'] (RR=1.0)
[HIT ] Q2: expected=['doc#5', 'doc#7'] | got=['doc#5', 'doc#3', 'doc#7'] (RR=1.0)
[HIT ] Q3: expected=['doc#10', 'doc#8'] | got=['doc#8', 'doc#10', 'doc#14'] (RR=1.0)
[HIT ] Q4: expected=['doc#11'] | got=['doc#11', 'doc#4', 'doc#20'] (RR=1.0)
[HIT ] Q5: expected=['doc#14'] | got=['doc#14', 'doc#10', 'doc#17'] (RR=1.0)
[HIT ] Q6: expected=['doc#19'] | got=['doc#19', 'doc#3', 'doc#7'] (RR=1.0)
[HIT ] Q7: expected=['doc#22'] | got=['doc#22', 'doc#2', 'doc#21'] (RR=1.0)
[HIT ] Q8: expected=['doc#17'] | got=['doc#17', 'doc#10', 'doc#8'] (RR=1.0)
Recall@3 (doc_id):      1.0000 (8/8)
Recall@3 (source_file): 1.0000 (8/8)
MRR@3:                  1.0000
```

- **Nhận xét:** Cả 8/8 câu hỏi trong `eval/golden_set.json` đều truy xuất đúng chunk mục tiêu ngay ở **vị trí #1** (`Recall@3 = 1.0000`, `MRR@3 = 1.0000`).

### 4.2. Kết quả Unit Test độc lập TV3 (`python tests/test_tv3_rag_skill_verifier.py`)

- Kết quả: **`TV3_ALL_TESTS_OK`** (exit code `0`), bao phủ đầy đủ:
  1. Kiểm tra `docs/` có 7 file chính sách sạch, không rò rỉ mã đơn hàng hay tồn kho.
  2. Kiểm tra chunking `doc#1`..`doc#23`, truy vấn không dấu (`"doi size trong bao nhieu ngay"`, `"bao nhieu tien duoc freeship"`), và `Recall@3 >= 0.875`.
  3. Kiểm tra `verify_citations()` và `check_citations_detailed()` cho 3 kịch bản: trích dẫn hợp lệ, thiếu `[doc#n]`, và bịa mã `[doc#99]`.
  4. Kiểm tra `load_return_skill()`, `parse_skill_frontmatter()`, `list_available_skills()`, và `verify_return.py` trên 7 tình huống (đủ điều kiện đổi size, đủ điều kiện hoàn tiền tính theo `delivered_date`, từ chối hoàn tiền do đổi ý, quá hạn 7 ngày, đơn đang giao `shipping`, mất tem mác/đã giặt, và chạy trực tiếp CLI).
  5. Kiểm tra `review_response()` trên 7 tình huống: duyệt câu trả lời chuẩn, chặn thiếu `[doc#n]`, chặn bịa `[doc#99]`, chặn mâu thuẫn chính sách (nói 30 ngày thay vì 7 ngày), chặn tự ý xác nhận đã hoàn tiền chưa qua duyệt, kích hoạt `handoff` khi khách đòi gặp nhân viên thật, và kiểm tra nhánh LLM Reviewer sửa câu trả lời qua mock `chat_fn`.

---

## 5. Hướng dẫn Chạy Nhanh & Ghi chú Ghép nối

### Chạy kiểm thử độc lập phần TV3 (không cần API key hay cài thêm thư viện ngoài)
```bash
# 1. Chạy toàn bộ bộ test TV3 (F5-skill, F6, F10)
python tests/test_tv3_rag_skill_verifier.py

# 2. Chạy đánh giá Recall@3 trên 8 câu golden_set.json
python -m src.rag.eval_retrieval

# 3. Chạy thử script kiểm tra điều kiện đổi trả qua CLI
python skills/return-exchange/scripts/verify_return.py --order-json "{\"order_id\": \"SV1002\", \"status\": \"delivered\", \"delivered_days_ago\": 3}" --action exchange
```

### Ghi chú khi ghép nối với nhóm (TV1, TV2, TV4)
- **Với TV1 (`src/agent.py`):** `default_dependencies()` đã import và gọi trực tiếp `search_policy`, `verify_citations`, `load_return_skill`, và `review_response` theo đúng chữ ký — **không cần sửa code ghép nối**. Nếu muốn bật thêm tầng LLM Reviewer của F10 khi chạy thật với `Qwen-27B`, chỉ cần đặt `VERIFIER_USE_LLM=true` trong `.env`.
- **Với TV2 (`data/orders.json`, `src/tools/`):** `verify_return.py` đã hỗ trợ cả trường `delivered_days_ago` (số nguyên) lẫn `delivered_date` / `delivered_at` (`YYYY-MM-DD`), nên tương thích mượt với dữ liệu đơn hàng của TV2.
- **Với TV4 (`eval/cases.json`, `runs/`):** Khi chạy eval end-to-end 10 case, số liệu `Recall@3 = 1.0000 (8/8)` từ `python -m src.rag.eval_retrieval` có thể đưa trực tiếp vào Mục 6 của `README.md`.
