"""[TV2] Đăng ký TOOL_REGISTRY và TOOL_SCHEMAS dùng chung cho Agent.

TOOL_REGISTRY là những gì vòng lặp agent được phép chạy theo lời gọi của MODEL. Model có thể bịa ra
(hoặc bị prompt injection ép gọi) một tool không có trong TOOL_SCHEMAS, nên tool mức 3 ở đây chỉ là
chốt chặn. Workflow duyệt (TV4) import hàm thật: `from src.tools import execute_refund_or_return`.
"""

from typing import Any

from src.contracts import ToolResult
from src.tools._contract import openai_schema
from src.tools.order_tools import check_inventory, lookup_order
from src.tools.refund_tools import execute_refund_or_return
from src.tools.ticket_tools import create_ticket


def _blocked_without_approval(*_: Any, **__: Any) -> ToolResult:
    return {
        "ok": False,
        "error": "Hoàn tiền/đổi trả phải được nhân viên duyệt, trợ lý không được tự thực hiện.",
        "hint": "Đừng gọi lại. Báo khách yêu cầu đang chờ nhân viên duyệt, hoặc ghi nhận bằng create_ticket.",
    }


TOOL_REGISTRY = {
    "lookup_order": lookup_order,
    "check_inventory": check_inventory,
    "create_ticket": create_ticket,
    "execute_refund_or_return": _blocked_without_approval,
}

# Chỉ công bố tool mức 0-1 cho model.
TOOL_SCHEMAS: list[dict] = [
    openai_schema(lookup_order, (
        "Tra trạng thái, ngày giao, sản phẩm và số tiền của đơn hàng. Dùng khi khách hỏi về đơn đã đặt "
        "hoặc trước khi xét đổi trả. Cần order_id HOẶC phone; thiếu cả hai thì hỏi khách, không đoán. "
        "Có order_id thì data là một đơn, chỉ có phone thì data là danh sách đơn. Chỉ đọc.")),
    openai_schema(check_inventory, (
        "Kiểm tra giá và số lượng tồn theo size, màu. Dùng khi khách hỏi còn hàng không hoặc muốn đổi "
        "size/màu. Không dùng để tư vấn chọn size (dùng search_policy). data là danh sách biến thể với "
        "stock và price_vnd; hết hàng thì trả lỗi kèm gợi ý thay thế trong hint. Chỉ đọc.")),
    openai_schema(create_ticket, (
        "Tạo ticket để nhân viên CSKH xử lý tiếp: khiếu nại, đổi trả, sự cố giao hàng. Dùng khi yêu cầu "
        "vượt khả năng của trợ lý. Không dùng cho câu hỏi tra cứu. CÓ GHI DỮ LIỆU: chỉ gọi một lần cho "
        "mỗi yêu cầu, rồi báo khách ticket_id trong data. Tạo ticket không có nghĩa là đã hoàn tiền.")),
]
