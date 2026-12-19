"""[TV2] F9 (Nâng cao): Expose API đơn hàng qua MCP Server (tham khảo s4_03).

Demo khoá học dùng FastMCP; từ mcp 2.x lớp này đổi tên thành MCPServer.

Chạy tay (thường do client tự khởi động qua stdio):  python -m src.mcp_server
Soi bằng Inspector:  npx @modelcontextprotocol/inspector python -m src.mcp_server
"""

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

from src.tools import TOOL_SCHEMAS
from src.tools.order_tools import check_inventory, lookup_order

# Chỉ expose tool mức 0. Tool ghi ở lại trong tiến trình agent, nơi có audit log và bước duyệt.
EXPOSED_TOOLS = (lookup_order, check_inventory)


def build_server() -> MCPServer:
    """Đăng ký đúng các hàm tool mà agent dùng trực tiếp, nên hai đường luôn cho cùng kết quả."""
    server = MCPServer("soi-viet-studio-orders", log_level="WARNING")
    descriptions = {s["function"]["name"]: s["function"]["description"] for s in TOOL_SCHEMAS}
    for fn in EXPOSED_TOOLS:
        server.tool(
            name=fn.__name__,
            description=descriptions[fn.__name__],
            annotations=ToolAnnotations(read_only_hint=True),
            structured_output=False,        # trả ToolResult nguyên vẹn dưới dạng JSON text
        )(fn)
    return server


def run_mcp_server() -> None:
    """Khởi chạy MCP Server (stdio) cung cấp tool lookup_order và check_inventory."""
    build_server().run()


if __name__ == "__main__":
    run_mcp_server()
