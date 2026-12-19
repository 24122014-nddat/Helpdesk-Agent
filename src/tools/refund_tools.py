"""[TV2] Tool ghi hoàn tiền / đổi trả vào data/refunds.json (Mức 3 - bắt buộc duyệt)."""

from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BeforeValidator, Field

from src.contracts import ToolResult
from src.tools._contract import OrderId, ToolInput, clean_code, fail, tool_contract
from src.tools._store import next_id, update_rows
from src.tools.order_tools import STATUS_LABELS, find_order

RETURN_WINDOW_DAYS = 7      # docs/01, docs/02: trong vòng 7 ngày kể từ ngày nhận hàng


def _reject_bool(value: Any) -> Any:
    if isinstance(value, bool):     # Python coi True là 1, sẽ thành hoàn 1 đồng
        raise ValueError("amount_vnd phải là số tiền")
    return value


class RefundInput(ToolInput):
    order_id: OrderId = Field(description="Mã đơn dạng SV + 4 chữ số, ví dụ SV1005")
    action: Annotated[Literal["refund", "exchange"], BeforeValidator(clean_code)] = Field(
        description="refund (hoàn tiền) hoặc exchange (đổi size/mẫu)")
    reason: str = Field(min_length=5, max_length=500, description="Lý do đã được nhân viên duyệt, từ 5 ký tự")
    amount_vnd: Annotated[int, BeforeValidator(_reject_bool)] = Field(
        ge=0, description="Số tiền hoàn (VNĐ, số nguyên); đổi hàng thì để 0")


@tool_contract(RefundInput)
def execute_refund_or_return(
    order_id: str,
    action: str,
    reason: str,
    amount_vnd: int,
) -> ToolResult:
    """Ghi giao dịch hoàn tiền/đổi hàng GIẢ LẬP. Chỉ gọi sau khi nhân viên đã duyệt ở interrupt().

    Hàm vẫn tự kiểm tra lại trạng thái, hạn 7 ngày, số tiền và giao dịch trùng: người duyệt có thể
    bấm nhầm, và workflow có thể resume hai lần. Điều kiện dựa trên LÝ DO (hàng giảm trên 50% chỉ đổi
    khi có lỗi sản xuất, còn tem mác...) thuộc về verify_return.py và người duyệt, không xét ở đây.
    """
    order = find_order(order_id)
    if order is None:
        return fail(f"Không tìm thấy đơn {order_id}.", "Kiểm tra lại mã đơn bằng lookup_order trước khi duyệt.")
    already = fail(f"Đơn {order_id} đã có giao dịch hoàn tiền/đổi hàng.",
                   "Mỗi đơn chỉ xử lý một lần. Không ghi lại; tra lookup_order để xem giao dịch đã có.")
    if order["resolution"]:
        return already
    if order["status"] != "delivered":
        return fail(f"Đơn {order_id} đang ở trạng thái '{STATUS_LABELS[order['status']]}', không thể hoàn/đổi.",
                    "Chỉ xử lý đơn đã giao. Tạo ticket bằng create_ticket nếu khách cần hỗ trợ khác.")
    if order["delivered_days_ago"] > RETURN_WINDOW_DAYS:
        return fail(f"Đơn {order_id} đã giao {order['delivered_days_ago']} ngày, quá hạn {RETURN_WINDOW_DAYS} ngày.",
                    "Từ chối theo chính sách đổi trả. Khách muốn xin ngoại lệ thì tạo ticket khiếu nại.")
    limit = order["total_vnd"] + order["shipping_fee_vnd"]
    if action == "refund" and not 0 < amount_vnd <= limit:
        return fail(f"Số tiền hoàn {amount_vnd} không hợp lệ.",
                    f"Số tiền phải lớn hơn 0 và không quá {limit} (tiền hàng cộng phí giao của đơn).")
    if action == "exchange" and amount_vnd != 0:
        return fail("Đổi hàng không kèm hoàn tiền mặt.", "Gọi lại với amount_vnd=0, hoặc dùng action='refund'.")

    def add(rows: list[dict[str, Any]]) -> ToolResult:
        if any(r["order_id"] == order_id for r in rows):     # kiểm lại trong khoá, chặn hai lần ghi đồng thời
            return already
        record = {
            "transaction_id": next_id(rows, "transaction_id", "RF"),
            "order_id": order_id,
            "customer_id": order["customer_id"],
            "action": action,
            "reason": reason,
            "amount_vnd": amount_vnd,
            "simulated": True,
            "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        }
        rows.append(record)
        return {"ok": True, "data": record}

    return update_rows("refunds.json", add)
