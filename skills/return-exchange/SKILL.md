---
name: return-exchange
description: Quy trình xử lý yêu cầu đổi size, đổi sản phẩm hoặc hoàn tiền cho khách hàng.
---

# Skill: Xử lý Đổi trả & Hoàn tiền

*(TV3 hoàn thiện nội dung chi tiết 150–250 dòng sau buổi họp chốt chính sách.)*

## 1. Quy trình từng bước (Workflow)
1. Xác nhận mã đơn hàng (`order_id`) hoặc số điện thoại (`phone`).
2. Gọi tool `lookup_order` để lấy ngày giao hàng, trạng thái đơn và giá trị sản phẩm.
3. Chạy bước kiểm tra điều kiện hợp lệ bằng `scripts/verify_return.py` và đối chiếu chính sách qua `search_policy`.
4. Nếu không đủ điều kiện: giải thích rõ lý do kèm trích dẫn `[doc#n]`.
5. Nếu đủ điều kiện đổi trả/hoàn tiền: gọi luồng duyệt có người xác nhận (`interrupt()`), không tự ý ghi dữ liệu khi chưa được duyệt.

## 2. Bước kiểm chứng (Verification)
- Xác nhận đã có kết quả kiểm tra từ `lookup_order` và `verify_return.py`.
- Mọi kết luận chính sách đều phải gắn trích dẫn `[doc#n]`.
