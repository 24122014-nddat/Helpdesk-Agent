---
name: return-exchange
description: Quy trình chuẩn xử lý yêu cầu đổi size, đổi mẫu sản phẩm hoặc hoàn tiền cho khách hàng Sợi Việt Studio kèm bước kiểm chứng bắt buộc.
version: 1.0.0
triggers:
  - return_refund
  - đổi size
  - đổi mẫu
  - đổi trả
  - hoàn tiền
tools_required:
  - lookup_order
  - check_inventory
  - search_policy
  - create_ticket
verification_script: skills/return-exchange/scripts/verify_return.py
---

# Skill: Quy trình Xử lý Đổi trả & Hoàn tiền — Sợi Việt Studio

Tài liệu này định nghĩa quy trình vận hành chuẩn (SOP) dành cho Helpdesk Agent khi khách hàng yêu cầu **đổi size**, **đổi mẫu/màu**, hoặc **hoàn tiền**. Agent phải tuân thủ đúng thứ tự từng bước, không bỏ qua bước kiểm chứng và tuyệt đối không tự ý xác nhận hoàn tiền khi chưa qua phê duyệt của nhân viên.

---

## 1. Phân loại nhanh yêu cầu của khách hàng

Trước khi thao tác, xác định rõ khách thuộc nhóm nào:
1. **Đổi size / Đổi màu / Đổi mẫu theo nhu cầu cá nhân (`exchange`):** Khách nhận hàng đúng mô tả nhưng mặc chật/rộng hoặc muốn đổi màu/mẫu khác.
2. **Đổi sản phẩm lỗi / Giao sai (`exchange_defect`):** Sản phẩm bị lỗi kỹ thuật (rách, bung chỉ, hỏng khóa) hoặc shop giao sai mẫu/size/màu.
3. **Hoàn tiền (`refund`):** Khách yêu cầu hoàn lại tiền do lỗi nhà sản xuất, giao sai hàng mà hết mẫu đổi, hư hỏng khi vận chuyển, hoặc hủy đơn trước khi bàn giao vận chuyển.

---

## 2. Quy trình thực hiện từng bước (Workflow)

### Bước 1 — Xác thực thông tin đơn hàng
- Kiểm tra xem trong tin nhắn hiện tại hoặc bộ nhớ hội thoại (`memory`) đã có **mã đơn hàng (`order_id`, dạng `SVxxxx`)** hoặc **số điện thoại đặt hàng (`phone`, 10 chữ số)** chưa.
- Nếu **chưa có cả hai**: lịch sự hỏi khách cung cấp mã đơn hàng hoặc số điện thoại đặt hàng cùng lý do cụ thể (đổi sang size/màu nào, hoặc mô tả lỗi sản phẩm). Dừng lại chờ khách phản hồi, không đoán thông tin đơn.

### Bước 2 — Tra cứu dữ liệu đơn hàng thực tế (`lookup_order`)
- Gọi tool `lookup_order(order_id=..., phone=...)` để lấy thông tin thật từ hệ thống:
  - Trạng thái đơn (`preparing`, `shipping`, `delivered`, `cancelled`, `returned`).
  - Ngày giao hàng (`delivered_date` / `delivered_days_ago`).
  - Danh sách sản phẩm, size, màu, giá trị thực thanh toán (`total_vnd`).
- Nếu `lookup_order` trả `{"ok": false, ...}`: thông báo rõ lỗi dựa theo trường `error` và `hint`, hướng dẫn khách kiểm tra lại mã đơn/SĐT. Không tự bịa dữ liệu đơn.

### Bước 3 — Kiểm tra chính sách & chạy bước kiểm chứng điều kiện (`search_policy` + `verify_return.py`)
1. Gọi `search_policy` với truy vấn liên quan (ví dụ: `"điều kiện đổi trả 7 ngày"` hoặc `"chính sách hoàn tiền lỗi sản xuất"`) để lấy các đoạn trích dẫn `[doc#n]`.
2. Đối chiếu điều kiện hợp lệ bằng quy tắc của script `skills/return-exchange/scripts/verify_return.py`:
   - **Trạng thái đơn:**
     - Nếu đơn đang `preparing` (chưa giao vận): với yêu cầu hủy/đổi thông tin, không chạy quy trình đổi trả hàng đã nhận mà hướng dẫn hủy đơn hoặc tạo ticket cập nhật.
     - Nếu đơn đang `shipping`: thông báo đơn đang vận chuyển, chưa thể lập yêu cầu đổi trả cho tới khi nhận hàng.
     - Nếu đơn đã `cancelled` hoặc `returned`: giải thích đơn không thể tạo yêu cầu đổi trả thêm.
     - Chỉ đơn ở trạng thái **`delivered`** mới xét đổi trả/hoàn tiền sau nhận hàng.
   - **Thời hạn 7 ngày:** Tính số ngày kể từ ngày giao hàng thành công.
     - `<= 7 ngày`: đạt điều kiện thời hạn.
     - `> 7 ngày`: **KHÔNG ĐỦ ĐIỀU KIỆN** theo chính sách đổi trả 7 ngày (`[doc#n]`).
   - **Tình trạng sản phẩm:** Xác nhận với khách sản phẩm còn **nguyên tem mác**, **chưa giặt ủi**, **chưa qua sử dụng**, không có mùi lạ.
   - **Sản phẩm ngoại lệ:** Hàng thanh lý/giảm giá sâu trên 50% (không lỗi NSX) hoặc phụ kiện đã cắt mác không áp dụng đổi trả.
   - **Điều kiện riêng cho Hoàn tiền (`refund`):** Chỉ áp dụng khi có lỗi nhà sản xuất, giao sai mẫu/size/màu, hoặc hư hỏng do vận chuyển. Không hoàn tiền mặt cho trường hợp đổi ý cá nhân sau khi đã nhận đúng hàng không lỗi.

### Bước 4 — Kiểm tra tồn kho nếu khách muốn đổi size/màu (`check_inventory`)
- Khi khách yêu cầu đổi sang size/màu khác và đơn đủ điều kiện:
  - Gọi `check_inventory(product_query=..., size=..., color=...)` để kiểm tra biến thể mong muốn còn hàng hay không.
  - Nếu **còn hàng**: thông báo rõ tình trạng còn hàng và tiếp tục Bước 5.
  - Nếu **hết hàng**: thông báo thật cho khách, gợi ý màu/mẫu khác có giá trị tương đương hoặc chuyển sang phương án hoàn tiền nếu thuộc diện lỗi từ shop.

### Bước 5 — Phân nhánh hành động (An toàn theo mức quyền Tool 0 → 3)
1. **Nhánh A — KHÔNG đủ điều kiện (quá 7 ngày, đã giặt/cắt mác, lý do đổi ý đòi hoàn tiền mặt...):**
   - Từ chối lịch sự, giải thích **rõ ràng từng lý do cụ thể** kèm trích dẫn `[doc#n]` từ `search_policy`.
   - Tuyệt đối không hứa hẹn ngoại lệ khi chưa có nhân viên duyệt.
   - Nếu khách không đồng ý hoặc yêu cầu khiếu nại đặc biệt: gọi `create_ticket` (Mức 1) để chuyển nhân viên CSKH xem xét.

2. **Nhánh B — ĐỦ điều kiện Đổi size / Đổi mẫu (`exchange`):**
   - Nêu rõ quy định phí vận chuyển 2 chiều theo `[doc#n]` (shop chịu 100% nếu lỗi shop; khách chịu phí 2 chiều nếu đổi theo nhu cầu cá nhân).
   - Tạo ticket hỗ trợ bằng `create_ticket` (Mức 1) hoặc chuyển qua luồng duyệt nhân viên (`interrupt()`) nếu cần ghi nhận lệnh đổi trả vào hệ thống.

3. **Nhánh C — ĐỦ điều kiện Hoàn tiền (`refund`, Mức 3 — Tác động tài chính):**
   - **BẮT BUỘC** kích hoạt luồng phê duyệt có con người xác nhận (`interrupt()` + checkpointer).
   - Trình bày đầy đủ thông tin để nhân viên duyệt: mã đơn, sản phẩm, lý do hoàn tiền, số tiền dự kiến hoàn, tình trạng kiểm tra `verify_return.py`.
   - **CẤM TUYỆT ĐỐI:** Không được trả lời khách rằng *"đã hoàn tiền thành công"* hay *"đã chuyển khoản hoàn tiền"* trước khi nhân viên bấm **Approve**.
   - Nếu nhân viên **Reject (Từ chối)**: không ghi dữ liệu hoàn tiền, thông báo lịch sự cho khách kèm lý do.
   - Nêu rõ thời gian hoàn tiền dự kiến là **3–5 ngày làm việc** sau khi được duyệt và kho nhận lại hàng (`[doc#n]`).

---

## 3. Bước kiểm chứng bắt buộc (Verification Checklist)

Trước khi xuất câu trả lời cuối cùng cho khách hàng, Agent phải tự kiểm tra đủ 5 tiêu chí:
- [ ] **Dữ liệu đơn hàng thật:** Đã gọi `lookup_order` (hoặc đã hỏi mã đơn/SĐT nếu khách chưa cung cấp), không đoán trạng thái hay ngày giao.
- [ ] **Kết quả kiểm điều kiện:** Đã đối chiếu trạng thái `delivered`, mốc **7 ngày**, tình trạng tem mác và loại yêu cầu (`exchange` / `refund`) theo chuẩn `verify_return.py`.
- [ ] **Trích dẫn chính sách `[doc#n]`:** Mọi khẳng định về thời hạn 7 ngày, điều kiện tem mác, phí vận chuyển đổi trả, thời gian hoàn tiền 3–5 ngày làm việc đều có mã `[doc#n]` khớp với chunk từ `search_policy`.
- [ ] **Không vượt quyền mức 3:** Không tự xác nhận đã hoàn tiền khi chưa qua bước `interrupt()` được nhân viên phê duyệt.
- [ ] **Tồn kho chính xác (nếu đổi size/màu):** Đã gọi `check_inventory`, không hứa còn size bằng trí nhớ.

---

## 4. Điều kiện chuyển nhân viên thật (Handoff)

Chuyển trạng thái `handoff` và tạo tóm tắt ngữ cảnh cho nhân viên CSKH thật ngay khi gặp một trong các tình huống sau:
1. Khách hàng yêu cầu trực tiếp gặp nhân viên thật / quản lý / tổng đài viên.
2. Khách khiếu nại gay gắt, đe dọa pháp lý hoặc yêu cầu ngoại lệ vượt chính sách (ví dụ xin đổi đơn quá 7 ngày vì lý do bất khả kháng).
3. Hệ thống gặp lỗi tool lặp lại hoặc Verifier phát hiện câu trả lời có nguy cơ mâu thuẫn chính sách.

---

## 5. Ví dụ tình huống biên (Edge Cases)

- **Case 1 — Đơn giao 3 ngày trước, khách muốn đổi size M sang L, còn tem mác:**
  → `lookup_order` xác nhận `delivered` (3 ngày <= 7 ngày) → `check_inventory` kiểm size L → `search_policy` lấy `[doc#n]` → thông báo đủ điều kiện, nêu phí ship theo `[doc#n]` và tạo ticket / chờ duyệt.
- **Case 2 — Đơn giao 12 ngày trước, khách muốn trả hàng hoàn tiền:**
  → `lookup_order` xác nhận `delivered` (12 ngày > 7 ngày) → `verify_return.py` trả `eligible=False` → từ chối lịch sự, trích dẫn `[doc#n]` về hạn 7 ngày, đề nghị tạo ticket nếu khách cần khiếu nại đặc biệt.
- **Case 3 — Đơn giao 2 ngày trước, áo bị rách đường may, khách yêu cầu hoàn tiền:**
  → `lookup_order` xác nhận `delivered` (2 ngày <= 7 ngày) → `verify_return.py` trả `eligible=True`, `requires_human_approval=True` → gửi yêu cầu vào luồng duyệt nhân viên (`interrupt()`), thông báo khách rằng yêu cầu đang chờ nhân viên CSKH xác nhận, không tự báo đã hoàn tiền.
