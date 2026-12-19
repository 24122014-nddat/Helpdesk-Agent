"""[TV2] F2-tools: Tool đọc trạng thái đơn hàng và tồn kho (Mức 0)."""

import re
from datetime import date, timedelta
from typing import Annotated, Any, Literal, Optional

from pydantic import BeforeValidator, Field

from src.contracts import ToolResult
from src.tools._contract import (
    OptionalOrderId,
    OptionalPhone,
    OptionalText,
    ToolInput,
    _blank_to_none,
    fail,
    fold,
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
MAX_VARIANTS = 24       # trần số dòng tồn kho trả về, giữ observation gọn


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


# ---------------- tồn kho ----------------

Size = Literal["S", "M", "L", "XL", "FREESIZE"]


def _clean_size(value: Any) -> Any:
    value = _blank_to_none(value)
    if not isinstance(value, str):
        return value
    value = re.sub(r"^SIZE\b|\s", "", value.upper())
    return "FREESIZE" if value in {"FREE", "F"} else value


class CheckInventoryInput(ToolInput):
    product_query: str = Field(min_length=1, max_length=100,
                               description="Tên hoặc mã sản phẩm, ví dụ 'áo sơ mi linen'. Không kèm size hay màu")
    size: Annotated[Optional[Size], BeforeValidator(_clean_size)] = Field(
        None, description="S, M, L, XL; phụ kiện (túi, mũ) dùng FREESIZE")
    color: OptionalText = Field(None, description="Màu sắc, ví dụ 'trắng', 'xanh navy'")


# Từ chỉ nhóm hàng: giúp xếp hạng, nhưng không đủ để coi là khớp khi khách hỏi một mẫu cụ thể.
_GENERIC = {"ao", "quan", "vay", "dam"}
_STOPWORDS = {"shop", "con", "hang", "khong", "san", "pham", "cai", "chiec", "loai", "size", "mau", "cho",
              "xem", "mua", "co", "nao", "s", "m", "l", "xl", "soi", "viet"}


def _tokens(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", fold(text)))


def _match_products(query: str) -> list[dict[str, Any]]:
    products = load_rows("inventory.json")
    by_sku = [p for p in products if fold(p["sku"]) == fold(query)]
    if by_sku:
        return by_sku
    words = _tokens(query) - _STOPWORDS
    specific = words - _GENERIC
    scored = []
    for p in products:
        # So từng tên gọi riêng (tên chính, alias), để từ của hai tên khác nhau không cộng dồn.
        names = [_tokens(n) for n in (p["name"], *p["aliases"])]
        score = max((len(specific & n), len(words & n)) for n in names)
        if score[0] or (not specific and score[1]):
            scored.append((score, p))
    best = max((s for s, _ in scored), default=None)
    return [p for s, p in scored if s == best]


def _describe(variants: list[dict[str, Any]], limit: int = 6) -> str:
    text = ", ".join(f"{v['name']} size {v['size']} màu {v['color']} (còn {v['stock']})" for v in variants[:limit])
    return text + (f" và {len(variants) - limit} lựa chọn khác" if len(variants) > limit else "")


@tool_contract(CheckInventoryInput)
def check_inventory(
    product_query: str,
    size: Optional[str] = None,
    color: Optional[str] = None,
) -> ToolResult:
    """Tìm tồn kho không phân biệt dấu. `data` là danh sách biến thể; hết sạch thì trả lỗi kèm hàng thay thế."""
    products = _match_products(product_query)
    if not products:
        names = "; ".join(p["name"] for p in load_rows("inventory.json"))
        return fail(f"Shop không có sản phẩm khớp '{product_query}'.",
                    f"Không bịa sản phẩm. Shop đang bán: {names}. Gọi lại với đúng một tên ở trên nếu phù hợp.")

    everything = [{"sku": p["sku"], "name": p["name"], "size": v["size"], "color": v["color"],
                   "stock": v["stock"], "price_vnd": p["price_vnd"]}
                  for p in products for v in p["variants"]]
    hits = [v for v in everything
            if (not size or v["size"] == size) and (not color or fold(color) in fold(v["color"]))]
    if not hits:
        options = "; ".join(
            f"{p['name']}: size {'/'.join(dict.fromkeys(v['size'] for v in p['variants']))}, "
            f"màu {'/'.join(dict.fromkeys(v['color'] for v in p['variants']))}" for p in products[:5])
        wanted = " ".join(filter(None, [f"size {size}" if size else "", f"màu {color}" if color else ""]))
        return fail(f"Không có biến thể {wanted} cho '{product_query}'.", f"Các lựa chọn đang bán: {options}.")
    if len(hits) > MAX_VARIANTS:
        return fail(f"'{product_query}' quá chung, khớp {len(products)} sản phẩm.",
                    "Gọi lại với một tên cụ thể, hoặc thêm size và màu. Các sản phẩm khớp: "
                    + "; ".join(p["name"] for p in products) + ".")
    if not any(v["stock"] for v in hits):
        others = [v for v in everything if v["stock"]]
        hint = f"Gợi ý còn hàng: {_describe(others)}." if others else "Gợi ý khách chọn sản phẩm khác."
        return fail(f"Hết hàng: {_describe(hits)}.", "Báo thật với khách là hết hàng. " + hint)
    return {"ok": True, "data": hits}
