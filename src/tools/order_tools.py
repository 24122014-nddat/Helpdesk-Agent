"""[TV2] F2-tools: Tool đọc trạng thái đơn hàng và tồn kho (Mức 0)."""

from datetime import date, timedelta
from typing import Any, Optional

from pydantic import Field

from src.contracts import ToolResult
from src.tools._contract import (
    OptionalOrderId,
    OptionalPhone,
    ToolInput,
    fail,
    tool_contract,
)
from src.tools._store import load_rows

STATUS_LABELS = {
    "preparing": "Đang đóng gói",
    "shipping": "Đang giao hàng",
    "delivered": "Đã giao",
    "cancelled": "Đã hủy",
    "returned": "Đã trả hàng/hoàn tiền",
}


class LookupOrderInput(ToolInput):
    order_id: OptionalOrderId = Field(None, description="Mã đơn dạng SV + 4 chữ số, ví dụ SV1001")
    phone: OptionalPhone = Field(None, description="SĐT đặt hàng, 10 chữ số bắt đầu bằng 0, ví dụ 0900123456")


def _days_ago(days: Optional[int]) -> Optional[str]:
    return None if days is None else (date.today() - timedelta(days=days)).isoformat()


def find_order(order_id: str) -> Optional[dict[str, Any]]:
    """Bản ghi đơn gốc, kèm giao dịch hoàn tiền/đổi hàng đã duyệt (nếu có) ở khoá `resolution`.

    Trạng thái sau hoàn tiền được suy ra từ refunds.json thay vì ghi thêm vào orders.json:
    chỉ một nơi ghi nên hai file không thể lệch nhau.
    """
    order = next((o for o in load_rows("orders.json") if o["order_id"] == order_id), None)
    return _with_resolution(order, load_rows("refunds.json")) if order else None


def _with_resolution(order: dict[str, Any], refunds: list[dict[str, Any]]) -> dict[str, Any]:
    done = next((r for r in refunds if r["order_id"] == order["order_id"]), None)
    status = "returned" if done and done["action"] == "refund" else order["status"]
    return {**order, "status": status, "resolution": done}


def _public_view(order: dict[str, Any]) -> dict[str, Any]:
    """Observation cho model: đủ field để quyết định, không có tên khách và SĐT đầy đủ."""
    view = {
        "order_id": order["order_id"],
        "customer_id": order["customer_id"],
        "phone": order["phone"][:4] + "***" + order["phone"][-3:],
        "status": order["status"],
        "status_label": STATUS_LABELS[order["status"]],
        "order_date": _days_ago(order["ordered_days_ago"]),
        "delivered_date": _days_ago(order["delivered_days_ago"]),
        "delivered_days_ago": order["delivered_days_ago"],
        "items": [{k: i[k] for k in ("name", "size", "color", "qty", "price_vnd")} for i in order["items"]],
        "discount_percent": order["discount_percent"],
        "total_vnd": order["total_vnd"],
        "shipping_fee_vnd": order["shipping_fee_vnd"],
        "payment_method": order["payment_method"],
    }
    if order["eta_in_days"] is not None:
        view["estimated_delivery_date"] = _days_ago(-order["eta_in_days"])
    if order["resolution"]:
        view["resolution"] = {k: order["resolution"][k] for k in ("transaction_id", "action", "amount_vnd")}
    return view


@tool_contract(LookupOrderInput)
def lookup_order(
    order_id: Optional[str] = None,
    phone: Optional[str] = None,
) -> ToolResult:
    """Tra đơn hàng. Có order_id thì `data` là một đơn; chỉ có phone thì `data` là danh sách đơn."""
    if not order_id and not phone:
        return fail("Thiếu cả order_id và phone.",
                    "Hỏi khách mã đơn (dạng SV1001) hoặc SĐT đặt hàng, rồi gọi lại.")
    if order_id:
        order = find_order(order_id)
        if order is None:
            return fail(f"Không tìm thấy đơn {order_id}.",
                        "Đừng gọi lại cùng mã này. Nhờ khách kiểm tra lại mã đơn, hoặc tra bằng SĐT đặt hàng.")
        if phone and order["phone"] != phone:
            return fail(f"SĐT khách cung cấp không khớp với đơn {order_id}.",
                        "Không tiết lộ thông tin đơn. Nhờ khách kiểm tra lại mã đơn hoặc SĐT đặt hàng.")
        return {"ok": True, "data": _public_view(order)}

    refunds = load_rows("refunds.json")
    orders = [o for o in load_rows("orders.json") if o["phone"] == phone]
    if not orders:
        return fail(f"Không có đơn nào đặt bằng SĐT {phone}.",
                    "Nhờ khách kiểm tra lại SĐT đặt hàng, hoặc cung cấp mã đơn dạng SV1001.")
    orders.sort(key=lambda o: o["ordered_days_ago"])
    return {"ok": True, "data": [_public_view(_with_resolution(o, refunds)) for o in orders]}


def check_inventory(
    product_query: str,
    size: Optional[str] = None,
    color: Optional[str] = None,
) -> ToolResult:
    """Kiểm tra tồn kho sản phẩm theo tên, size và màu sắc trong data/inventory.json."""
    return {
        "ok": False,
        "error": "Chưa triển khai check_inventory.",
        "hint": "TV2: Đọc data/inventory.json (>= 10 sản phẩm hư cấu) và trả ToolResult chuẩn.",
    }
