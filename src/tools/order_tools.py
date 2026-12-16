"""[TV2] F2-tools: Tool đọc trạng thái đơn hàng và tồn kho (Mức 0)."""

from typing import Optional

from src.contracts import ToolResult


def lookup_order(
    order_id: Optional[str] = None,
    phone: Optional[str] = None,
) -> ToolResult:
    """Tra cứu đơn hàng theo order_id hoặc phone trong data/orders.json."""
    return {
        "ok": False,
        "error": "Chưa triển khai lookup_order.",
        "hint": "TV2: Đọc data/orders.json (>= 20 đơn hư cấu) và trả ToolResult chuẩn.",
    }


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
