"""[TV3] F5-skill: Script kiểm tra điều kiện đổi trả (thời hạn, trạng thái đơn, điều kiện sản phẩm)."""

from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from datetime import date, datetime
from typing import Any, Optional

# Từ khóa lý do hợp lệ để xét hoàn tiền (lỗi shop / vận chuyển / hủy trước giao)
_VALID_REFUND_REASON_KEYWORDS = (
    "loi",
    "rach",
    "bung chi",
    "hong",
    "hu hong",
    "giao sai",
    "sai mau",
    "sai size",
    "nham mau",
    "nham size",
    "phai mau",
    "van chuyen",
    "khong dung",
    "defective",
    "damaged",
    "wrong_item",
)


def _fold(text: str) -> str:
    """Chuyển tiếng Việt sang không dấu chữ thường để so khớp từ khóa ổn định."""
    normalized = (text or "").replace("đ", "d").replace("Đ", "d")
    decomposed = unicodedata.normalize("NFD", normalized)
    return "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn").lower().strip()


def _parse_date(value: Any) -> Optional[date]:
    """Chuyển đổi chuỗi ngày (YYYY-MM-DD hoặc ISO datetime) thành đối tượng date."""
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if not isinstance(value, str) or not value.strip():
        return None
    raw = value.strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%Y/%m/%d"):
        try:
            return datetime.strptime(raw[:10], fmt).date()
        except ValueError:
            continue
    try:
        return datetime.fromisoformat(raw.replace("Z", "+00:00")).date()
    except ValueError:
        return None


def _compute_days_since_delivery(
    order: dict[str, Any],
    reference_date: Optional[str] = None,
) -> Optional[int]:
    """Tính số ngày kể từ khi giao hàng thành công từ nhiều định dạng dữ liệu đơn khác nhau."""
    if "delivered_days_ago" in order and order["delivered_days_ago"] is not None:
        try:
            return int(order["delivered_days_ago"])
        except (TypeError, ValueError):
            return None

    ref = _parse_date(reference_date) if reference_date else date.today()
    if ref is None:
        ref = date.today()

    for key in ("delivered_date", "delivered_at", "delivery_date"):
        delivered = _parse_date(order.get(key))
        if delivered is not None:
            return (ref - delivered).days
    return None


def verify_return_eligibility(
    order: dict[str, Any],
    days_limit: int = 7,
    *,
    action: str = "exchange",
    reason: str = "",
    has_tags: bool = True,
    is_washed_or_used: bool = False,
    reference_date: Optional[str] = None,
) -> dict[str, Any]:
    """Kiểm tra đơn hàng có đủ điều kiện đổi trả/hoàn tiền trong hạn days_limit ngày hay không.

    Tham số:
    - order: dict thông tin đơn hàng từ `lookup_order` (chứa `order_id`, `status`,
      `delivered_days_ago` hoặc `delivered_date`, tùy chọn `discount_percent`).
    - days_limit: số ngày tối đa kể từ ngày nhận hàng (mặc định 7 ngày theo chính sách).
    - action: `"exchange"` (đổi size/mẫu) hoặc `"refund"` (hoàn tiền).
    - reason: lý do khách yêu cầu đổi trả/hoàn tiền.
    - has_tags: sản phẩm còn nguyên tem mác hay không.
    - is_washed_or_used: sản phẩm đã giặt ủi hoặc đã qua sử dụng hay chưa.
    - reference_date: ngày tham chiếu YYYY-MM-DD (dùng khi test deterministic).
    """
    normalized_action = _fold(action) or "exchange"
    if normalized_action in ("hoan tien", "hoan", "refund"):
        normalized_action = "refund"
    else:
        normalized_action = "exchange"

    if not isinstance(order, dict) or not order:
        return {
            "eligible": False,
            "order_id": None,
            "action": normalized_action,
            "status": None,
            "days_since_delivery": None,
            "days_limit": days_limit,
            "requires_human_approval": False,
            "reason": "Thiếu dữ liệu đơn hàng hợp lệ. Cần gọi lookup_order trước khi kiểm tra.",
            "policy_refs": ["01_chinh_sach_doi_tra.md"],
            "next_step": "ask_order_info",
        }

    order_id = order.get("order_id")
    status = str(order.get("status", "")).strip().lower()
    days_since = _compute_days_since_delivery(order, reference_date=reference_date)
    folded_reason = _fold(reason)

    # 1) Kiểm tra trạng thái đơn hàng
    if status == "preparing":
        return {
            "eligible": False,
            "order_id": order_id,
            "action": normalized_action,
            "status": status,
            "days_since_delivery": None,
            "days_limit": days_limit,
            "requires_human_approval": False,
            "reason": (
                f"Đơn hàng {order_id} đang được đóng gói (chưa giao hàng), chưa áp dụng quy trình đổi trả sau nhận hàng. "
                "Khách có thể yêu cầu hủy đơn hoặc đổi thông tin trước khi bàn giao vận chuyển."
            ),
            "policy_refs": ["07_faq_dat_hang.md"],
            "next_step": "offer_cancel_or_ticket",
        }

    if status == "shipping":
        return {
            "eligible": False,
            "order_id": order_id,
            "action": normalized_action,
            "status": status,
            "days_since_delivery": None,
            "days_limit": days_limit,
            "requires_human_approval": False,
            "reason": (
                f"Đơn hàng {order_id} đang trong quá trình giao hàng (shipping). "
                "Chỉ có thể kiểm tra đổi trả sau khi đơn được giao thành công."
            ),
            "policy_refs": ["01_chinh_sach_doi_tra.md", "07_faq_dat_hang.md"],
            "next_step": "wait_for_delivery",
        }

    if status != "delivered":
        return {
            "eligible": False,
            "order_id": order_id,
            "action": normalized_action,
            "status": status or "unknown",
            "days_since_delivery": days_since,
            "days_limit": days_limit,
            "requires_human_approval": False,
            "reason": (
                f"Đơn hàng {order_id} có trạng thái '{status or 'không xác định'}', "
                "không thuộc diện đủ điều kiện đổi trả/hoàn tiền."
            ),
            "policy_refs": ["01_chinh_sach_doi_tra.md"],
            "next_step": "reject_with_policy",
        }

    # 2) Kiểm tra thời hạn 7 ngày kể từ ngày giao hàng
    if days_since is None:
        return {
            "eligible": False,
            "order_id": order_id,
            "action": normalized_action,
            "status": status,
            "days_since_delivery": None,
            "days_limit": days_limit,
            "requires_human_approval": False,
            "reason": (
                f"Không xác định được ngày giao hàng của đơn {order_id} để kiểm tra thời hạn {days_limit} ngày. "
                "Cần nhân viên CSKH xác minh trên hệ thống vận chuyển."
            ),
            "policy_refs": ["01_chinh_sach_doi_tra.md"],
            "next_step": "handoff_or_ticket",
        }

    if days_since < 0:
        return {
            "eligible": False,
            "order_id": order_id,
            "action": normalized_action,
            "status": status,
            "days_since_delivery": days_since,
            "days_limit": days_limit,
            "requires_human_approval": False,
            "reason": f"Ngày giao hàng của đơn {order_id} không hợp lệ (số ngày = {days_since}).",
            "policy_refs": ["01_chinh_sach_doi_tra.md"],
            "next_step": "handoff_or_ticket",
        }

    if days_since > days_limit:
        return {
            "eligible": False,
            "order_id": order_id,
            "action": normalized_action,
            "status": status,
            "days_since_delivery": days_since,
            "days_limit": days_limit,
            "requires_human_approval": False,
            "reason": (
                f"Đơn hàng {order_id} đã giao được {days_since} ngày, vượt quá thời hạn đổi trả "
                f"{days_limit} ngày theo chính sách của Sợi Việt Studio."
            ),
            "policy_refs": ["01_chinh_sach_doi_tra.md"],
            "next_step": "reject_with_policy",
        }

    # 3) Kiểm tra tình trạng sản phẩm (tem mác, chưa giặt/sử dụng)
    if not has_tags or is_washed_or_used:
        issues: list[str] = []
        if not has_tags:
            issues.append("không còn nguyên tem mác")
        if is_washed_or_used:
            issues.append("đã giặt ủi hoặc đã qua sử dụng")
        return {
            "eligible": False,
            "order_id": order_id,
            "action": normalized_action,
            "status": status,
            "days_since_delivery": days_since,
            "days_limit": days_limit,
            "requires_human_approval": False,
            "reason": (
                f"Sản phẩm trong đơn {order_id} không đáp ứng điều kiện đổi trả vì "
                f"{' và '.join(issues)}."
            ),
            "policy_refs": ["01_chinh_sach_doi_tra.md"],
            "next_step": "reject_with_policy",
        }

    # 4) Kiểm tra sản phẩm thanh lý / giảm giá sâu trên 50% (trừ lỗi NSX)
    is_defect_reason = any(
        re.search(rf"\b{re.escape(kw)}\b", folded_reason)
        for kw in _VALID_REFUND_REASON_KEYWORDS
    )
    discount_pct = order.get("discount_percent") or 0
    if isinstance(discount_pct, (int, float)) and discount_pct > 50 and not is_defect_reason:
        return {
            "eligible": False,
            "order_id": order_id,
            "action": normalized_action,
            "status": status,
            "days_since_delivery": days_since,
            "days_limit": days_limit,
            "requires_human_approval": False,
            "reason": (
                f"Đơn hàng {order_id} thuộc chương trình giảm giá sâu trên 50% ({discount_pct}%) "
                "nên không áp dụng đổi trả nếu không có lỗi từ nhà sản xuất."
            ),
            "policy_refs": ["01_chinh_sach_doi_tra.md"],
            "next_step": "reject_with_policy",
        }

    # 5) Kiểm tra điều kiện riêng cho Hoàn tiền (refund)
    if normalized_action == "refund":
        if folded_reason and not is_defect_reason:
            return {
                "eligible": False,
                "order_id": order_id,
                "action": normalized_action,
                "status": status,
                "days_since_delivery": days_since,
                "days_limit": days_limit,
                "requires_human_approval": False,
                "reason": (
                    f"Đơn hàng {order_id} không đủ điều kiện hoàn tiền mặt vì lý do '{reason}' "
                    "không thuộc diện lỗi nhà sản xuất, giao sai hàng hoặc hư hỏng vận chuyển. "
                    "Khách vẫn có thể đổi size/đổi mẫu trong hạn 7 ngày."
                ),
                "policy_refs": ["02_chinh_sach_hoan_tien.md", "01_chinh_sach_doi_tra.md"],
                "next_step": "offer_exchange_instead",
            }
        return {
            "eligible": True,
            "order_id": order_id,
            "action": "refund",
            "status": status,
            "days_since_delivery": days_since,
            "days_limit": days_limit,
            "requires_human_approval": True,
            "reason": (
                f"Đơn hàng {order_id} đủ điều kiện sơ bộ để xét hoàn tiền "
                f"(đã giao {days_since}/{days_limit} ngày, còn tem mác, chưa sử dụng). "
                "Bắt buộc chuyển qua bước nhân viên CSKH phê duyệt (interrupt) trước khi ghi nhận hoàn tiền."
            ),
            "policy_refs": ["02_chinh_sach_hoan_tien.md"],
            "next_step": "trigger_refund_approval",
        }

    # 6) Đủ điều kiện đổi size / đổi mẫu
    return {
        "eligible": True,
        "order_id": order_id,
        "action": "exchange",
        "status": status,
        "days_since_delivery": days_since,
        "days_limit": days_limit,
        "requires_human_approval": True,
        "reason": (
            f"Đơn hàng {order_id} đủ điều kiện đổi size/đổi mẫu "
            f"(đã giao {days_since}/{days_limit} ngày, sản phẩm còn nguyên tem mác và chưa qua sử dụng)."
        ),
        "policy_refs": ["01_chinh_sach_doi_tra.md"],
        "next_step": "check_inventory_and_create_ticket_or_approval",
    }


def _main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Kiểm tra điều kiện đổi trả/hoàn tiền đơn hàng.")
    parser.add_argument("--order-json", required=True, help="Chuỗi JSON biểu diễn thông tin đơn hàng.")
    parser.add_argument("--action", default="exchange", choices=["exchange", "refund"])
    parser.add_argument("--reason", default="", help="Lý do đổi trả hoặc hoàn tiền.")
    parser.add_argument("--days-limit", type=int, default=7)
    parser.add_argument("--no-tags", action="store_true", help="Đánh dấu sản phẩm đã mất tem mác.")
    parser.add_argument("--used", action="store_true", help="Đánh dấu sản phẩm đã giặt hoặc sử dụng.")
    parser.add_argument("--ref-date", default=None, help="Ngày tham chiếu YYYY-MM-DD.")
    args = parser.parse_args()

    try:
        order = json.loads(args.order_json)
    except json.JSONDecodeError as exc:
        print(json.dumps({"eligible": False, "reason": f"JSON không hợp lệ: {exc}"}, ensure_ascii=False))
        sys.exit(1)

    result = verify_return_eligibility(
        order,
        days_limit=args.days_limit,
        action=args.action,
        reason=args.reason,
        has_tags=not args.no_tags,
        is_washed_or_used=args.used,
        reference_date=args.ref_date,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    _main()
