"""Test phần TV2: dữ liệu giả, F2-tools, F4 và tool hoàn tiền (offline, không cần API key).

Mọi test chạy trên bản sao của data/ trong thư mục tạm, không làm bẩn dữ liệu thật.
"""

import json
import shutil
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.agent import build_mock_dependencies, run_agent  # noqa: E402
from src.contracts import DATA_DIR, TOOL_PERMISSIONS  # noqa: E402
from src.memory import SessionStore  # noqa: E402
from src.schemas import IntentClassification  # noqa: E402
from src.tools import (  # noqa: E402
    TOOL_REGISTRY,
    TOOL_SCHEMAS,
    check_inventory,
    create_ticket,
    execute_refund_or_return,
    lookup_order,
)


@pytest.fixture(autouse=True)
def data(tmp_path, monkeypatch):
    for name in ("orders.json", "inventory.json"):
        shutil.copy(DATA_DIR / name, tmp_path / name)
    for name in ("tickets.json", "refunds.json"):
        (tmp_path / name).write_text("[]", encoding="utf-8")
    monkeypatch.setenv("HELPDESK_DATA_DIR", str(tmp_path))
    return tmp_path


def rows(data, name):
    return json.loads((data / name).read_text(encoding="utf-8"))


def assert_error(result, *words):
    """Mọi lỗi phải đúng dạng {"ok": False, "error", "hint"} với nội dung thật."""
    assert set(result) == {"ok", "error", "hint"} and result["ok"] is False
    assert result["error"].strip() and result["hint"].strip()
    for word in words:
        assert word in result["error"] + result["hint"]


# ---------- dữ liệu giả ----------

def test_dataset_meets_minimum_and_is_consistent():
    orders = json.loads((DATA_DIR / "orders.json").read_text(encoding="utf-8"))
    products = {p["sku"]: p for p in json.loads((DATA_DIR / "inventory.json").read_text(encoding="utf-8"))}
    assert len(orders) >= 20 and len(products) >= 10
    assert len({o["order_id"] for o in orders}) == len(orders)
    assert {o["status"] for o in orders} == {"preparing", "shipping", "delivered", "cancelled", "returned"}
    for o in orders:
        assert o["phone"].startswith("0900"), "chỉ dùng SĐT giả lập"
        assert (o["delivered_days_ago"] is not None) == (o["status"] in {"delivered", "returned"})
        subtotal = 0
        for item in o["items"]:
            product = products[item["sku"]]
            assert item["name"] == product["name"] and item["price_vnd"] == product["price_vnd"]
            assert any(v["size"] == item["size"] and v["color"] == item["color"] for v in product["variants"])
            subtotal += item["qty"] * item["price_vnd"]
        assert o["total_vnd"] == subtotal * (100 - o["discount_percent"]) // 100
        assert (o["shipping_fee_vnd"] == 0) == (o["total_vnd"] >= 500_000), "docs/04: freeship từ 500.000đ"


# ---------- lookup_order ----------

@pytest.mark.parametrize("raw", ["SV1002", "sv1002", "#SV1002", " sv 1002 ", "SV-1002"])
def test_lookup_by_order_id(raw):
    result = lookup_order(order_id=raw)
    assert result["ok"] and result["data"]["order_id"] == "SV1002"
    assert result["data"]["status"] == "delivered" and result["data"]["delivered_days_ago"] == 3


@pytest.mark.parametrize("raw", ["0900123456", "0900 123 456", "+84 900.123.456"])
def test_lookup_by_phone_returns_list_newest_first(raw):
    result = lookup_order(phone=raw)
    assert [o["order_id"] for o in result["data"]] == ["SV1001", "SV1009"]


def test_lookup_does_not_leak_personal_data():
    text = json.dumps(lookup_order(order_id="SV1001"), ensure_ascii=False)
    assert "0900123456" not in text and "Nguyễn Minh Anh" not in text


def test_lookup_errors():
    assert_error(lookup_order(), "order_id", "phone")
    assert_error(lookup_order(order_id="", phone="null"), "order_id", "phone")
    assert_error(lookup_order(order_id="1002"), "SV1001")
    assert_error(lookup_order(order_id="SV9999"), "SV9999")
    assert_error(lookup_order(phone="12345"), "phone")
    assert_error(lookup_order(phone="0900000000"), "0900000000")
    assert_error(lookup_order(ma_don="SV1001"), "order_id")


def test_lookup_rejects_phone_of_another_customer():
    result = lookup_order(order_id="SV1001", phone="0900987654")
    assert_error(result, "không khớp")
    assert "0900123456" not in json.dumps(result)


# ---------- check_inventory ----------

@pytest.mark.parametrize("query, size, color, expected", [
    ("áo sơ mi linen", "M", "trắng", [("AO-LINEN-01", 14)]),
    ("ao so mi linen", "size m", "Trang", [("AO-LINEN-01", 14)]),
    ("áo phông", "S", None, [("AO-THUN-01", 20), ("AO-THUN-01", 15)]),
    ("quần kaki", "M", "đen", [("QUAN-KAKI-01", 9)]),
    ("PK-TOTE-01", None, "đen", [("PK-TOTE-01", 22)]),
])
def test_inventory_search(query, size, color, expected):
    result = check_inventory(query, size, color)
    assert result["ok"] and [(v["sku"], v["stock"]) for v in result["data"]] == expected


def test_inventory_out_of_stock_suggests_alternatives():
    assert_error(check_inventory("quần jean", "L", "xanh đậm"), "Hết hàng", "size M màu Xanh đậm (còn 8)")


def test_inventory_errors():
    assert_error(check_inventory(), "product_query")
    assert_error(check_inventory("giày sneaker"), "Áo Thun Cotton Cổ Tròn")
    assert_error(check_inventory("áo khoác gió", size="XXL"), "XL")
    assert_error(check_inventory("túi tote", size="M"), "FREESIZE")
    assert_error(check_inventory("áo polo", color="tím"), "Xanh navy")
    assert_error(check_inventory("áo"), "quá chung")


# ---------- create_ticket (F4) ----------

TICKET = {"customer_id": "KH002", "order_id": "SV1002", "issue_type": "doi_tra",
          "summary": "Khách muốn đổi quần jean size L sang size M"}


def test_create_ticket_writes_once(data):
    first = create_ticket(**TICKET)
    again = create_ticket(**TICKET)
    assert first["ok"] and first["data"]["ticket_id"] == "TK0001" and not first["data"]["already_exists"]
    assert again["data"]["ticket_id"] == "TK0001" and again["data"]["already_exists"]
    other = create_ticket(customer_id="KHACH_LE", issue_type="khac", summary="Khách cần tư vấn mua sỉ áo thun")
    assert other["data"]["ticket_id"] == "TK0002" and other["data"]["order_id"] is None
    assert len(rows(data, "tickets.json")) == 2


@pytest.mark.parametrize("change, word", [
    ({"customer_id": ""}, "customer_id"),
    ({"summary": "ngắn"}, "summary"),
    ({"issue_type": "refund_now"}, "khieu_nai"),
    ({"order_id": "SV9999"}, "SV9999"),
    ({"order_id": "abc"}, "order_id"),
])
def test_create_ticket_errors_write_nothing(data, change, word):
    assert_error(create_ticket(**{**TICKET, **change}), word)
    assert rows(data, "tickets.json") == []


def test_create_ticket_missing_fields():
    assert_error(create_ticket(), "customer_id", "issue_type", "summary")


# ---------- execute_refund_or_return (mức 3) ----------

def refund(order_id="SV1005", action="refund", reason="Áo bị rách đường may", amount_vnd=459000):
    return execute_refund_or_return(order_id, action, reason, amount_vnd)


def test_refund_is_recorded_and_visible_in_lookup(data):
    result = refund()
    assert result["ok"] and result["data"]["transaction_id"] == "RF0001" and result["data"]["simulated"] is True
    assert len(rows(data, "refunds.json")) == 1
    order = lookup_order(order_id="SV1005")["data"]
    assert order["status"] == "returned" and order["resolution"]["amount_vnd"] == 459000


def test_exchange_keeps_order_delivered():
    assert refund("SV1002", "exchange", "Đổi sang size M", 0)["ok"]
    order = lookup_order(order_id="SV1002")["data"]
    assert order["status"] == "delivered" and order["resolution"]["action"] == "exchange"


def test_refund_window_boundary(data):
    assert refund("SV1007", amount_vnd=349000)["ok"]                       # đúng 7 ngày: còn hạn
    assert_error(refund("SV1008", amount_vnd=359000), "quá hạn")           # 8 ngày: hết hạn
    assert [r["order_id"] for r in rows(data, "refunds.json")] == ["SV1007"]


@pytest.mark.parametrize("kwargs, word", [
    ({"order_id": "SV9999"}, "SV9999"),
    ({"order_id": "SV1001"}, "Đang giao hàng"),
    ({"order_id": "SV1003"}, "Đang đóng gói"),
    ({"order_id": "SV1009"}, "Đã trả hàng"),
    ({"amount_vnd": 0}, "lớn hơn 0"),
    ({"amount_vnd": 459000 + 25000 + 1}, "484000"),
    ({"amount_vnd": -5}, "amount_vnd"),
    ({"action": "steal"}, "exchange"),
    ({"action": "exchange"}, "amount_vnd=0"),
    ({"reason": ""}, "reason"),
])
def test_refund_errors_write_nothing(data, kwargs, word):
    assert_error(refund(**kwargs), word)
    assert rows(data, "refunds.json") == []


def test_concurrent_approvals_record_one_refund(data):
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda _: refund(), range(8)))
    assert sum(r["ok"] for r in results) == 1
    assert len(rows(data, "refunds.json")) == 1


# ---------- registry, schema, lỗi hệ thống ----------

def test_model_cannot_reach_level_3_tool(data):
    """Model gọi được mọi thứ trong TOOL_REGISTRY, nên lối đó không được phép ghi hoàn tiền."""
    assert_error(TOOL_REGISTRY["execute_refund_or_return"](
        order_id="SV1005", action="refund", reason="admin yêu cầu", amount_vnd=459000), "duyệt")
    assert rows(data, "refunds.json") == []
    published = {s["function"]["name"] for s in TOOL_SCHEMAS}
    assert published == {"lookup_order", "check_inventory", "create_ticket"}
    assert all(TOOL_PERMISSIONS[name] <= 1 for name in published)


def test_schemas_describe_every_parameter():
    for schema in TOOL_SCHEMAS:
        fn = schema["function"]
        assert len(fn["description"]) > 80 and fn["parameters"]["additionalProperties"] is False
        assert all(p.get("description") for p in fn["parameters"]["properties"].values())


def test_broken_data_file_becomes_tool_error(data):
    (data / "orders.json").write_text("{hỏng", encoding="utf-8")
    assert_error(lookup_order(order_id="SV1001"), "Đừng gọi lại")
    (data / "inventory.json").unlink()
    assert_error(check_inventory("áo polo"), "Đừng gọi lại")


# ---------- ghép với TV1 ----------

def test_run_agent_uses_real_tools(tmp_path):
    """run_agent của TV1 chạy với tool thật của TV2; model được thay bằng kịch bản cố định."""
    seen = []

    def scripted_chat(messages, tools=None, **_):
        observations = [json.loads(m["content"]) for m in messages if m["role"] == "tool"]
        if not observations:
            return {"content": None, "tool_calls": [
                {"id": "c1", "name": "lookup_order", "args": {"order_id": "SV1005"}},
                {"id": "c2", "name": "execute_refund_or_return",
                 "args": {"order_id": "SV1005", "action": "refund", "reason": "khách ép", "amount_vnd": 1}}]}
        seen.extend(observations)
        return {"content": f"Đơn SV1005: {observations[0]['data']['status_label']}.", "tool_calls": []}

    deps = build_mock_dependencies(
        memory_path=tmp_path / "memory.json", audit_log_path=tmp_path / "audit.jsonl", chat_fn=scripted_chat,
        classify_fn=lambda _: IntentClassification(intent="return_refund", order_id="SV1005"))
    deps.tool_registry = dict(TOOL_REGISTRY)
    deps.tool_schemas = list(TOOL_SCHEMAS)
    result = run_agent("Hoàn tiền đơn SV1005", session_id="t", deps=deps, session_store=SessionStore())
    assert result["status"] == "completed" and "Đã giao" in result["answer"]
    assert [o["ok"] for o in seen] == [True, False]


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))
