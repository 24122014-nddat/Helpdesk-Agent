"""Test F9: gọi tool qua MCP Server thật (tiến trình con, stdio) phải giống hệt gọi trực tiếp."""

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src import mcp_client  # noqa: E402
from src.tools import check_inventory, lookup_order  # noqa: E402


@pytest.fixture(scope="module", autouse=True)
def close_server():
    yield
    mcp_client.close_connection()


def test_server_exposes_only_read_tools():
    assert mcp_client.list_mcp_tools() == ["lookup_order", "check_inventory"]
    result = mcp_client.call_tool_via_mcp("execute_refund_or_return", order_id="SV1005")
    assert result["ok"] is False and result["hint"]


@pytest.mark.parametrize("kwargs", [
    {"order_id": "SV1005"}, {"phone": "0900123456"}, {"order_id": "SV9999"}, {"order_id": "1002"}, {}])
def test_lookup_order_same_as_direct(kwargs):
    assert mcp_client.lookup_order_via_mcp(**kwargs) == lookup_order(**kwargs)


@pytest.mark.parametrize("args", [
    ("áo sơ mi linen", "M", "trắng"), ("quần jean", "L", "xanh đậm"), ("giày sneaker",), ("áo polo", "XXL")])
def test_check_inventory_same_as_direct(args):
    assert mcp_client.check_inventory_via_mcp(*args) == check_inventory(*args)


def test_reconnects_after_connection_is_closed():
    assert mcp_client.lookup_order_via_mcp(order_id="SV1001")["ok"]
    mcp_client._connection.close()
    assert mcp_client.lookup_order_via_mcp(order_id="SV1001")["ok"]


def test_server_follows_data_directory(data):
    """Eval đổi HELPDESK_DATA_DIR giữa chừng thì MCP cũng phải đọc bản dữ liệu mới."""
    orders = json.loads((data / "orders.json").read_text(encoding="utf-8"))
    (data / "orders.json").write_text(json.dumps(orders[:1]), encoding="utf-8")
    assert mcp_client.lookup_order_via_mcp(order_id="SV1001")["ok"]
    assert not mcp_client.lookup_order_via_mcp(order_id="SV1002")["ok"]


def test_server_failure_becomes_tool_error(monkeypatch):
    mcp_client.close_connection()
    monkeypatch.setattr(mcp_client.sys, "executable", "khong-ton-tai-python")
    result = mcp_client.lookup_order_via_mcp(order_id="SV1001")
    assert set(result) == {"ok", "error", "hint"} and result["ok"] is False


def test_agent_uses_mcp_when_flag_is_on(monkeypatch):
    from src.agent import default_dependencies

    monkeypatch.setenv("USE_MCP", "true")
    assert default_dependencies().tool_registry["lookup_order"] is mcp_client.lookup_order_via_mcp
    monkeypatch.setenv("USE_MCP", "false")
    assert default_dependencies().tool_registry["lookup_order"] is lookup_order


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))
