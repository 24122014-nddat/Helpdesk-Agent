"""[TV1] Giao diện CLI tương tác cho Helpdesk Agent (hỗ trợ --mock để test độc lập)."""

import argparse
import uuid

from src.agent import build_mock_dependencies, default_dependencies, run_agent
from src.memory import CustomerMemory


def main() -> None:
    parser = argparse.ArgumentParser(description="Helpdesk Agent CLI - Sợi Việt Studio")
    parser.add_argument("--mock", action="store_true", help="Chạy với bộ công cụ mock của TV1 (không cần chờ TV2–TV4)")
    parser.add_argument("--budget", type=int, default=6, help="Ngân sách bước tối đa mỗi lượt")
    parser.add_argument("--max-repeats", type=int, default=2, help="Số lần lặp tool tối đa")
    args = parser.parse_args()

    deps = build_mock_dependencies() if args.mock else default_dependencies()
    session_id = str(uuid.uuid4())[:8]
    print(f"Helpdesk Agent CLI (mode={'MOCK' if args.mock else 'FULL'}, session={session_id})")
    print("Lệnh hỗ trợ: '/new' (mở phiên mới test F3), '/facts' (xem fact đã lưu), 'exit' (thoát)")
    customer_id = input("Mã khách hàng (vd KH001, bỏ trống nếu khách mới): ").strip() or None

    while True:
        user_msg = input("\nKhách hàng: ").strip()
        if user_msg.lower() in {"exit", "quit"}:
            break
        if not user_msg:
            continue
        if user_msg == "/new":
            session_id = str(uuid.uuid4())[:8]
            print(f"[Đã mở phiên mới: session={session_id}]")
            continue
        if user_msg == "/facts":
            if not customer_id:
                print("[Chưa có customer_id]")
            else:
                text = CustomerMemory(deps.memory_path).format_for_prompt(customer_id)
                print(text or "[Chưa có fact nào được lưu]")
            continue

        try:
            res = run_agent(
                user_msg,
                session_id=session_id,
                customer_id=customer_id,
                max_steps=args.budget,
                max_repeats=args.max_repeats,
                deps=deps,
            )
            print(f"Agent [{res['status']} | intent={res['intent']}]: {res['answer']}")
            if res["citations"]:
                print(f"Trích dẫn: {', '.join(res['citations'])}")
            if res["status"] == "awaiting_approval":
                choice = input("Nhân viên duyệt hoàn tiền/đổi trả? (y/n): ").strip().lower()
                res2 = run_agent(
                    "",
                    session_id=session_id,
                    customer_id=customer_id,
                    approval_decision=(choice == "y"),
                    deps=deps,
                )
                print(f"Agent [{res2['status']}]: {res2['answer']}")
        except NotImplementedError as exc:
            print(f"[Module chưa hoàn thiện] {exc}")


if __name__ == "__main__":
    main()
