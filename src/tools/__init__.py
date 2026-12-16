"""[TV2] Đăng ký TOOL_REGISTRY và TOOL_SCHEMAS dùng chung cho Agent."""

from src.tools.order_tools import check_inventory, lookup_order
from src.tools.refund_tools import execute_refund_or_return
from src.tools.ticket_tools import create_ticket

TOOL_REGISTRY = {
    "lookup_order": lookup_order,
    "check_inventory": check_inventory,
    "create_ticket": create_ticket,
    "execute_refund_or_return": execute_refund_or_return,
}

TOOL_SCHEMAS: list[dict] = []
