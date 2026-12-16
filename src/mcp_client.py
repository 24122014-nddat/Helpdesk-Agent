"""[TV2] F9 (Nâng cao): Client adapter để Agent gọi Tool qua MCP (tham khảo s4_04)."""

from typing import Optional

from src.contracts import ToolResult


def lookup_order_via_mcp(
    order_id: Optional[str] = None,
    phone: Optional[str] = None,
) -> ToolResult:
    """Gọi tool lookup_order thông qua MCP Server thay vì import trực tiếp."""
    return {
        "ok": False,
        "error": "Chưa triển khai MCP Client.",
        "hint": "TV2: Kết nối tới src/mcp_server.py theo mẫu s4_04_mcp_agent.py.",
    }
