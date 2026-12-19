"""Unit test tra tồn kho: khách gõ kiểu gì thì cũng phải ra đúng sản phẩm, không đúng thì phải báo không có."""

import json

import pytest

from src.contracts import DATA_DIR
from src.tools import check_inventory
from src.tools.order_tools import MAX_VARIANTS

pytestmark = pytest.mark.usefixtures("data")
PRODUCTS = json.loads((DATA_DIR / "inventory.json").read_text(encoding="utf-8"))
VARIANTS = [(p, v) for p in PRODUCTS for v in p["variants"]]


def skus(result):
    assert result["ok"], result
    return {v["sku"] for v in result["data"]}


@pytest.mark.parametrize("query, expected", [
    # tên thường gọi, viết tắt, số nhiều, không dấu, viết hoa
    ("quần jean", {"QUAN-JEAN-01"}),
    ("quần jeans", {"QUAN-JEAN-01"}),
    ("jeans", {"QUAN-JEAN-01"}),
    ("quần bò", {"QUAN-JEAN-01"}),
    ("QUAN JEAN", {"QUAN-JEAN-01"}),
    ("áo thun", {"AO-THUN-01"}),
    ("áo phông", {"AO-THUN-01"}),
    ("áo thun nam", {"AO-THUN-01"}),
    ("áo polo", {"AO-POLO-01"}),
    ("sơ mi", {"AO-LINEN-01", "AO-OXFORD-01"}),
    ("áo sơmi", {"AO-LINEN-01", "AO-OXFORD-01"}),
    ("áo tay dài", {"AO-LINEN-01"}),
    ("áo khoác", {"AO-KHOAC-01"}),
    ("áo chống nắng", {"AO-KHOAC-01"}),
    ("áo dài tay", {"AO-LINEN-01"}),
    ("áo thun có cổ", {"AO-POLO-01"}),
    ("áo nỉ có mũ", {"AO-HOODIE-01"}),
    ("shop còn bán áo polo nam không", {"AO-POLO-01"}),
    ("quần đũi", {"QUAN-LINEN-01"}),
    ("đầm suông", {"DAM-SUONG-01"}),
    ("dam suong", {"DAM-SUONG-01"}),
    ("váy đầm", {"DAM-SUONG-01"}),
    ("shorts", {"QUAN-SHORT-01"}),
    ("áo khóac", {"AO-KHOAC-01"}),
    ("hoodie", {"AO-HOODIE-01"}),
    ("quần đùi", {"QUAN-SHORT-01"}),
    ("quần ống rộng", {"QUAN-LINEN-01"}),
    ("chân váy", {"VAY-MIDI-01"}),
    ("đầm", {"DAM-SUONG-01"}),
    ("túi tote", {"PK-TOTE-01"}),
    # từ chỉ loại hàng phải được tôn trọng
    ("mũ", {"PK-MU-01"}),
    ("nón", {"PK-MU-01"}),
    ("mũ kaki", {"PK-MU-01"}),
    ("quần kaki", {"QUAN-KAKI-01"}),
    ("quần linen", {"QUAN-LINEN-01"}),
    ("áo linen", {"AO-LINEN-01"}),
    ("phụ kiện", {"PK-TOTE-01", "PK-MU-01"}),
    ("váy", {"VAY-MIDI-01", "DAM-SUONG-01"}),
    ("AO-POLO-01", {"AO-POLO-01"}),
])
def test_query_finds_the_right_products(query, expected):
    assert skus(check_inventory(query)) == expected


def test_long_pants_do_not_match_long_sleeves():
    assert skus(check_inventory("quần dài", size="M")) == {"QUAN-JEAN-01", "QUAN-KAKI-01", "QUAN-LINEN-01"}


@pytest.mark.parametrize("query", [
    "áo mưa", "áo dài", "áo len", "áo vest", "áo kaki", "đầm maxi", "mũ len", "quần áo", "màu đen", "giày", "tất", "???", "Sợi Việt"])
def test_products_the_shop_does_not_sell(query):
    result = check_inventory(query)
    assert not result["ok"] and "không có sản phẩm" in result["error"]


@pytest.mark.parametrize("query, size, color, expected", [
    ("áo thun trắng size M", None, None, {("AO-THUN-01", "M", "Trắng")}),
    ("ao thun trang m", None, None, {("AO-THUN-01", "M", "Trắng")}),
    ("quần jean xanh nhạt", "L", None, {("QUAN-JEAN-01", "L", "Xanh nhạt")}),
    ("áo trắng", "S", None, {(s, "S", "Trắng") for s in ("AO-THUN-01", "AO-POLO-01", "AO-LINEN-01", "AO-OXFORD-01")}),
    ("áo polo", "m", "màu xanh", {("AO-POLO-01", "M", "Xanh navy")}),
    ("áo polo", "M", "Xanh", {("AO-POLO-01", "M", "Xanh navy")}),
    ("áo polo size S M", None, "xanh", {("AO-POLO-01", "S", "Xanh navy"), ("AO-POLO-01", "M", "Xanh navy")}),
    ("áo thun đen và trắng", "M", None, {("AO-THUN-01", "M", "Đen"), ("AO-THUN-01", "M", "Trắng")}),
    ("quần jean", "M", "đen hoặc xanh đậm", {("QUAN-JEAN-01", "M", "Xanh đậm")}),
    # tham số size/color riêng luôn thắng phần ghi lẫn trong tên
    ("áo thun trắng size M", "S", "đen", {("AO-THUN-01", "S", "Đen")}),
])
def test_size_and_color_written_inside_the_query(query, size, color, expected):
    result = check_inventory(query, size, color)
    assert result["ok"], result
    assert {(v["sku"], v["size"], v["color"]) for v in result["data"]} == expected


@pytest.mark.parametrize("query, size, color, wanted", [
    ("áo thun size XXL", None, None, "XXL"),
    ("quần jean size 30", None, None, "30"),
    ("áo thun đỏ", None, None, "đỏ"),
    ("áo thun", "M", "màu tím", "tím"),
    ("áo polo", "M", "xanh dương", "xanh dương"),
    ("quan jean xanh dam", "M", "đen", "đen"),
])
def test_unavailable_size_or_color_is_reported(query, size, color, wanted):
    result = check_inventory(query, size, color)
    assert not result["ok"] and wanted in result["error"] and "đang bán" in result["hint"]


def test_unaccented_dark_blue_is_a_color_not_a_dress():
    assert {v["color"] for v in check_inventory("quan jean xanh dam")["data"]} == {"Xanh đậm"}


def test_be_color_is_not_confused_with_kids():
    """'bé' bỏ dấu thành 'be', không được hiểu là màu be."""
    assert {v["color"] for v in check_inventory("áo linen cho bé")["data"]} == {"Trắng", "Be"}
    assert {v["color"] for v in check_inventory("áo linen màu be")["data"]} == {"Be"}


@pytest.mark.parametrize("product, variant", VARIANTS, ids=lambda x: x.get("sku") or f"{x['size']}-{x['color']}")
def test_every_variant_reports_exact_stock_and_price(product, variant):
    """Đối chiếu toàn bộ 100 biến thể với file gốc."""
    result = check_inventory(product["name"], variant["size"], variant["color"])
    if variant["stock"] == 0:
        assert not result["ok"] and "Hết hàng" in result["error"] and product["name"] in result["error"]
        return
    assert result == {"ok": True, "data": [{
        "sku": product["sku"], "name": product["name"], "size": variant["size"], "color": variant["color"],
        "stock": variant["stock"], "price_vnd": product["price_vnd"]}]}


@pytest.mark.parametrize("product", PRODUCTS, ids=lambda p: p["sku"])
def test_every_alias_leads_to_its_product(product):
    for alias in product["aliases"]:
        assert product["sku"] in skus(check_inventory(alias, size=product["variants"][0]["size"])), alias


def test_out_of_stock_hint_only_offers_items_in_stock():
    hint = check_inventory("áo hoodie", color="xám")["hint"]
    assert "màu Đen" in hint and "màu Xám" not in hint and "(còn 0)" not in hint


def test_result_size_is_bounded():
    for query in ("áo", "quần", "váy", "phụ kiện", "sơ mi"):
        result = check_inventory(query)
        assert len(result.get("data", [])) <= MAX_VARIANTS
    assert "quá chung" in check_inventory("áo")["error"]
