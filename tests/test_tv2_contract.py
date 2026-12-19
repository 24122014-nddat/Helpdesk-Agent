"""Unit test lớp nền (validate, schema, lưu trữ) và đối chiếu từng đơn hàng với dữ liệu gốc."""

import json
from datetime import date, timedelta

import pytest

from src.contracts import DATA_DIR
from src.tools import (
    TOOL_REGISTRY,
    TOOL_SCHEMAS,
    _store,
    check_inventory,
    create_ticket,
    execute_refund_or_return,
    lookup_order,
    refund_tools,
)
from src.tools._contract import fold

pytestmark = pytest.mark.usefixtures("data")
ORDERS = json.loads((DATA_DIR / "orders.json").read_text(encoding="utf-8"))


def is_error(result):
    return set(result) == {"ok", "error", "hint"} and result["ok"] is False and bool(result["error"] and result["hint"])


# ---------- đối chiếu từng đơn ----------

@pytest.mark.parametrize("raw", ORDERS, ids=lambda o: o["order_id"])
def test_lookup_matches_source(raw):
    order = lookup_order(order_id=raw["order_id"])["data"]
    for key in ("order_id", "customer_id", "status", "delivered_days_ago", "discount_percent",
                "total_vnd", "shipping_fee_vnd", "payment_method"):
        assert order[key] == raw[key], key
    assert [(i["name"], i["size"], i["color"], i["qty"], i["price_vnd"]) for i in order["items"]] == [
        (i["name"], i["size"], i["color"], i["qty"], i["price_vnd"]) for i in raw["items"]]
    today = date.today()
    assert order["order_date"] == str(today - timedelta(days=raw["ordered_days_ago"]))
    delivered = raw["delivered_days_ago"]
    assert order["delivered_date"] == (None if delivered is None else str(today - timedelta(days=delivered)))
    if raw["eta_in_days"] is None:
        assert "estimated_delivery_date" not in order
    else:
        assert order["estimated_delivery_date"] == str(today + timedelta(days=raw["eta_in_days"]))
    assert raw["phone"] not in json.dumps(order) and raw["customer_name"] not in json.dumps(order, ensure_ascii=False)


@pytest.mark.parametrize("phone", sorted({o["phone"] for o in ORDERS}))
def test_lookup_by_phone_returns_exactly_that_customer(phone):
    expected = {o["order_id"] for o in ORDERS if o["phone"] == phone}
    assert {o["order_id"] for o in lookup_order(phone=phone)["data"]} == expected


@pytest.mark.parametrize("raw", ORDERS, ids=lambda o: o["order_id"])
def test_refund_allowed_only_for_recent_deliveries(raw):
    allowed = raw["status"] == "delivered" and raw["delivered_days_ago"] <= 7
    result = execute_refund_or_return(raw["order_id"], "refund", "Sản phẩm bị lỗi", raw["total_vnd"])
    assert result["ok"] is allowed or is_error(result) and not allowed
    assert len(_store.load_rows("refunds.json")) == int(allowed)


def test_refund_amount_limits():
    """SV1005: tiền hàng 459.000đ, phí giao 25.000đ."""
    assert is_error(execute_refund_or_return("SV1005", "refund", "Áo bị rách", 484001))
    assert execute_refund_or_return("SV1005", "refund", "Áo bị rách", 484000)["ok"]


def test_second_refund_is_explained_as_duplicate():
    """Phải nói rõ là đã có giao dịch, không được báo chung chung là sai trạng thái."""
    assert execute_refund_or_return("SV1005", "refund", "Áo bị rách", 459000)["ok"]
    again = execute_refund_or_return("SV1005", "refund", "Áo bị rách", 459000)
    assert is_error(again) and "đã có giao dịch" in again["error"]


def test_refund_written_between_check_and_save_is_not_doubled(monkeypatch):
    """Hai người duyệt cùng lúc: giao dịch kia được ghi ngay sau khi ta đã kiểm tra đơn xong."""
    real = refund_tools.find_order

    def slow_find(order_id):
        order = real(order_id)
        monkeypatch.setattr(refund_tools, "find_order", real)
        assert execute_refund_or_return(order_id, "refund", "Người duyệt khác", 459000)["ok"]
        return order

    monkeypatch.setattr(refund_tools, "find_order", slow_find)
    assert is_error(execute_refund_or_return("SV1005", "refund", "Áo bị rách", 459000))
    assert [r["reason"] for r in _store.load_rows("refunds.json")] == ["Người duyệt khác"]


# ---------- đầu vào ----------

@pytest.mark.parametrize("raw", ["0900123456", "+84900123456", "84900123456", "(0900) 123-456", "0900.123.456"])
def test_phone_formats(raw):
    assert len(lookup_order(phone=raw)["data"]) == 2


@pytest.mark.parametrize("raw", ["SV10011", "SV100", "XX1001", "SV１００１", 1001, ["SV1001"]])
def test_bad_order_ids(raw):
    assert is_error(lookup_order(order_id=raw))


@pytest.mark.parametrize("amount", [True, "nhiều", 459000.5, -1, None])
def test_refund_amount_must_be_an_amount_of_money(amount):
    assert is_error(execute_refund_or_return("SV1005", "refund", "Áo bị rách", amount))
    assert _store.load_rows("refunds.json") == []


@pytest.mark.parametrize("raw", ["KHIEU_NAI", "Khiếu nại", "khieu-nai"])
def test_issue_type_spelling(raw):
    assert create_ticket("KH001", None, raw, "Khách phàn nàn về đóng gói")["data"]["issue_type"] == "khieu_nai"


def test_refund_action_spelling():
    assert execute_refund_or_return("SV1005", "REFUND", "Áo bị rách", 459000)["data"]["action"] == "refund"


def test_ticket_must_belong_to_the_orders_customer():
    ticket = {"order_id": "SV1002", "issue_type": "khieu_nai", "summary": "Quần bị bung chỉ ở gấu"}
    wrong = create_ticket(customer_id="KH001", **ticket)
    assert is_error(wrong) and "KH002" in wrong["hint"]
    assert _store.load_rows("tickets.json") == []
    assert create_ticket(customer_id="KH002", **ticket)["ok"]
    assert create_ticket(customer_id="KHACH_LE", **ticket)["ok"]


def test_ticket_positional_order_follows_contract():
    data = create_ticket("KH009", None, "khac", "Khách hỏi mua sỉ số lượng lớn")["data"]
    assert (data["customer_id"], data["order_id"], data["issue_type"]) == ("KH009", None, "khac")


@pytest.mark.parametrize("length, ok", [(9, False), (10, True), (500, True), (501, False)])
def test_ticket_summary_length(length, ok):
    result = create_ticket("KHACH_LE", None, "khac", "x" * length)
    assert result["ok"] is ok
    assert len(json.dumps(result, ensure_ascii=False)) < 900, "lỗi không được lặp lại nguyên văn đầu vào dài"


def test_different_ticket_is_not_treated_as_duplicate():
    base = {"customer_id": "KH002", "order_id": "SV1002", "issue_type": "doi_tra", "summary": "Đổi sang size M giúp"}
    ids = [create_ticket(**base)["data"]["ticket_id"],
           create_ticket(**{**base, "issue_type": "khieu_nai"})["data"]["ticket_id"],
           create_ticket(**{**base, "summary": "Đổi sang size S giúp"})["data"]["ticket_id"],
           create_ticket(**{**base, "summary": "ĐỔI sang  size M giúp"})["data"]["ticket_id"]]
    assert ids == ["TK0001", "TK0002", "TK0003", "TK0001"]


def test_closed_ticket_does_not_block_a_new_one(data):
    args = ("KH002", "SV1002", "doi_tra", "Đổi sang size M giúp")
    create_ticket(*args)
    rows = _store.load_rows("tickets.json")
    rows[0]["status"] = "closed"
    (data / "tickets.json").write_text(json.dumps(rows), encoding="utf-8")
    assert create_ticket(*args)["data"]["ticket_id"] == "TK0002"


def test_blocked_refund_accepts_any_call_shape():
    blocked = TOOL_REGISTRY["execute_refund_or_return"]
    for result in (blocked(), blocked("SV1005", "refund", "x", 1), blocked(order_id="SV1005", la="x")):
        assert is_error(result)


# ---------- schema và lưu trữ ----------

def test_schema_matches_function_signatures():
    required = {s["function"]["name"]: s["function"]["parameters"]["required"] for s in TOOL_SCHEMAS}
    assert required == {"lookup_order": [], "check_inventory": ["product_query"],
                        "create_ticket": ["customer_id", "issue_type", "summary"]}
    json.dumps(TOOL_SCHEMAS)


def test_fold():
    assert fold("  Áo  KHOÁC Đen ") == "ao khoac den"


def test_next_id_continues_after_gaps():
    rows = [{"id": "TK0002"}, {"id": "TK0010"}]
    assert _store.next_id(rows, "id", "TK") == "TK0011" and _store.next_id([], "id", "TK") == "TK0001"


def test_failed_write_keeps_old_file(data, monkeypatch):
    create_ticket("KHACH_LE", None, "khac", "Ticket đầu tiên đã lưu")
    before = (data / "tickets.json").read_bytes()

    def broken_replace(*_):
        raise OSError("đĩa đầy")

    monkeypatch.setattr(_store.os, "replace", broken_replace)
    assert is_error(create_ticket("KHACH_LE", None, "khac", "Ticket thứ hai không lưu được"))
    assert (data / "tickets.json").read_bytes() == before


def test_locked_file_is_retried(monkeypatch):
    real, calls = _store.os.replace, []

    def locked_twice(src, dst):
        calls.append(1)
        if len(calls) < 3:
            raise PermissionError("file đang được đọc")
        return real(src, dst)

    monkeypatch.setattr(_store.os, "replace", locked_twice)
    monkeypatch.setattr(_store.time, "sleep", lambda _: None)
    assert create_ticket("KHACH_LE", None, "khac", "Ghi lại sau khi file bị khoá")["ok"]
    assert len(calls) == 3


def test_data_file_must_be_a_list(data):
    (data / "inventory.json").write_text("{}", encoding="utf-8")
    assert is_error(check_inventory("áo polo"))


def test_repository_ledgers_are_committed_empty():
    for name in ("tickets.json", "refunds.json"):
        assert json.loads((DATA_DIR / name).read_text(encoding="utf-8")) == []
