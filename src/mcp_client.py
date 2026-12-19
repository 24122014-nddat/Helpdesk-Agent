"""[TV2] F9 (Nâng cao): Client adapter để Agent gọi Tool qua MCP (tham khảo s4_04).

Bật bằng USE_MCP=true trong .env. Các hàm *_via_mcp có cùng chữ ký và cùng kết quả với tool thường.
Thử nhanh:  python -m src.mcp_client SV1001
"""

import asyncio
import atexit
import json
import os
import sys
import threading
from concurrent.futures import Future
from typing import Any, Callable, Coroutine, Optional

from mcp import Client, StdioServerParameters

from src.contracts import PROJECT_ROOT, ToolResult

TIMEOUT_SECONDS = 30.0


def _server_params() -> StdioServerParameters:
    # SDK chỉ truyền cho server vài biến môi trường an toàn, nên FITAI_API_KEY không lọt sang tiến trình con.
    env = {"PYTHONUTF8": "1"}
    if os.environ.get("HELPDESK_DATA_DIR"):
        env["HELPDESK_DATA_DIR"] = os.path.abspath(os.environ["HELPDESK_DATA_DIR"])
    return StdioServerParameters(command=sys.executable, args=["-m", "src.mcp_server"],
                                 cwd=str(PROJECT_ROOT), env=env)


class _Connection:
    """Một phiên MCP sống trong luồng nền, dùng lại cho mọi lời gọi.

    Khởi động server mất vài giây nên không thể làm lại ở mỗi lời gọi tool. Phiên được mở và đóng
    trong cùng một coroutine vì SDK yêu cầu như vậy.
    """

    def __init__(self, params: StdioServerParameters) -> None:
        self.params = params
        self._ready: Future = Future()
        self._thread = threading.Thread(target=lambda: asyncio.run(self._serve()), daemon=True)
        self._thread.start()
        self._ready.result(TIMEOUT_SECONDS)

    async def _serve(self) -> None:
        self._loop, self._stop = asyncio.get_running_loop(), asyncio.Event()
        try:
            async with Client(self.params) as client:
                self._client = client
                self._ready.set_result(None)
                await self._stop.wait()
        except Exception as exc:  # noqa: BLE001  chuyển lỗi khởi động sang luồng đang chờ
            if not self._ready.done():
                self._ready.set_exception(exc)

    def run(self, request: Callable[[Client], Coroutine[Any, Any, Any]]) -> Any:
        if not self._thread.is_alive():
            raise ConnectionError("Phiên MCP đã đóng")
        coro = asyncio.wait_for(request(self._client), TIMEOUT_SECONDS)
        return asyncio.run_coroutine_threadsafe(coro, self._loop).result(TIMEOUT_SECONDS + 5)

    def close(self) -> None:
        if self._thread.is_alive():
            self._loop.call_soon_threadsafe(self._stop.set)
            self._thread.join(10)


_lock = threading.Lock()
_connection: Optional[_Connection] = None


def close_connection() -> None:
    """Đóng phiên MCP và tắt server con (tự gọi khi chương trình thoát)."""
    global _connection
    if _connection is not None:
        connection, _connection = _connection, None
        connection.close()


atexit.register(close_connection)


def _request(request: Callable[[Client], Coroutine[Any, Any, Any]]) -> Any:
    global _connection
    with _lock:
        params = _server_params()
        if _connection is not None and _connection.params != params:     # đổi HELPDESK_DATA_DIR
            close_connection()
        reused = _connection is not None
        if _connection is None:
            _connection = _Connection(params)
        try:
            return _connection.run(request)
        except Exception as exc:  # noqa: BLE001
            close_connection()
            if not reused or isinstance(exc, TimeoutError):
                raise
            # Server cũ đã chết: nối lại một lần. An toàn vì server chỉ expose tool đọc.
            _connection = _Connection(params)
            return _connection.run(request)


def call_tool_via_mcp(name: str, **kwargs: Any) -> ToolResult:
    """Gọi một tool trên MCP Server; mọi sự cố kết nối đều về dạng {"ok", "error", "hint"}."""
    args = {key: value for key, value in kwargs.items() if value is not None}
    try:
        result = _request(lambda client: client.call_tool(name, args))
        text = "".join(getattr(block, "text", "") for block in result.content)
        if not result.is_error:
            return json.loads(text)
    except Exception as exc:  # noqa: BLE001  server chết, quá hạn hay JSON hỏng đều không được làm sập agent
        return {"ok": False, "error": f"Không gọi được MCP Server ({type(exc).__name__}).",
                "hint": "Báo khách hệ thống tra cứu tạm gián đoạn và chuyển nhân viên CSKH."}
    return {"ok": False, "error": f"MCP Server từ chối lời gọi {name}: {text}",
            "hint": "Kiểm tra lại tên và kiểu tham số rồi gọi lại."}


def list_mcp_tools() -> list[str]:
    """Tên các tool mà MCP Server công bố."""
    return [tool.name for tool in _request(lambda client: client.list_tools()).tools]


def lookup_order_via_mcp(
    order_id: Optional[str] = None,
    phone: Optional[str] = None,
) -> ToolResult:
    """Gọi tool lookup_order thông qua MCP Server thay vì import trực tiếp."""
    return call_tool_via_mcp("lookup_order", order_id=order_id, phone=phone)


def check_inventory_via_mcp(
    product_query: str,
    size: Optional[str] = None,
    color: Optional[str] = None,
) -> ToolResult:
    """Gọi tool check_inventory thông qua MCP Server thay vì import trực tiếp."""
    return call_tool_via_mcp("check_inventory", product_query=product_query, size=size, color=color)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    print("Tool trên MCP Server:", list_mcp_tools())
    print(json.dumps(lookup_order_via_mcp(order_id=sys.argv[1] if len(sys.argv) > 1 else "SV1001"),
                     ensure_ascii=False, indent=2))
