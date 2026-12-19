"""[TV2] F4: Tool ghi tạo ticket hỗ trợ với Tool Contract đủ 4 thành phần (Mức 1)."""

from datetime import datetime
from typing import Annotated, Any, Literal, Optional

from pydantic import BeforeValidator, Field

from src.contracts import ToolResult
from src.tools._contract import OptionalOrderId, ToolInput, clean_code, fail, fold, tool_contract
from src.tools._store import next_id, update_rows
from src.tools.order_tools import find_order


class CreateTicketInput(ToolInput):
    customer_id: str = Field(
        pattern=r"^[A-Za-z0-9_\-]{2,40}$",
        description="Mã khách, lấy từ customer_id của lookup_order. Khách chưa có mã thì dùng KHACH_LE")
    order_id: OptionalOrderId = Field(None, description="Mã đơn liên quan, ví dụ SV1001; bỏ trống nếu không có")
    issue_type: Annotated[Literal["doi_tra", "hoan_tien", "khieu_nai", "giao_hang", "khac"],
                          BeforeValidator(clean_code)] = Field(
        description="Một trong: doi_tra, hoan_tien, khieu_nai, giao_hang, khac")
    summary: str = Field(min_length=10, max_length=500,
                         description="Tóm tắt yêu cầu của khách, 10 đến 500 ký tự")


@tool_contract(CreateTicketInput)
def create_ticket(
    customer_id: str,
    order_id: Optional[str] = None,
    issue_type: str = "",
    summary: str = "",
) -> ToolResult:
    """Tạo ticket CSKH mới và lưu vào data/tickets.json.

    Tool Contract (4 thành phần, theo s2_04_tool_contract.py):
    1. Mục đích: ghi nhận yêu cầu cần nhân viên xử lý tiếp. Không dùng để tra cứu hay hoàn tiền.
    2. Input schema: CreateTicketInput (customer_id, issue_type, summary bắt buộc; order_id tuỳ chọn).
    3. Output: {"ok": True, "data": {"ticket_id", ..., "already_exists"}}.
    4. Lỗi/khôi phục: {"ok": False, "error", "hint"}; gọi lại y hệt không tạo ticket trùng.
    """
    if order_id:
        order = find_order(order_id)
        if order is None:
            return fail(f"Không tìm thấy đơn {order_id} nên chưa tạo ticket.",
                        "Kiểm tra lại mã đơn với khách, hoặc bỏ trống order_id nếu yêu cầu không gắn với đơn nào.")
        if customer_id not in (order["customer_id"], "KHACH_LE"):
            return fail(f"Đơn {order_id} không thuộc khách {customer_id} nên chưa tạo ticket.",
                        f"Kiểm tra lại mã đơn. Nếu đúng đơn này thì dùng customer_id={order['customer_id']}.")

    def add(rows: list[dict[str, Any]]) -> dict[str, Any]:
        same = (customer_id, order_id, issue_type, fold(summary))
        for row in rows:
            if row["status"] == "open" and same == (
                    row["customer_id"], row["order_id"], row["issue_type"], fold(row["summary"])):
                return {**row, "already_exists": True}
        ticket = {
            "ticket_id": next_id(rows, "ticket_id", "TK"),
            "customer_id": customer_id,
            "order_id": order_id,
            "issue_type": issue_type,
            "summary": summary,
            "status": "open",
            "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        }
        rows.append(ticket)
        return {**ticket, "already_exists": False}

    return {"ok": True, "data": update_rows("tickets.json", add)}
