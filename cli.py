"""[TV1] Giao diện CLI tương tác cho Helpdesk Agent."""

import uuid

from src.agent import run_agent


def main() -> None:
    session_id = str(uuid.uuid4())[:8]
    print(f"Helpdesk Agent CLI (session={session_id}). Gõ 'exit' để thoát.")
    customer_id = input("Mã khách hàng (bỏ trống nếu khách mới): ").strip() or None

    while True:
        user_msg = input("\nKhách hàng: ").strip()
        if user_msg.lower() in {"exit", "quit"}:
            break
        if not user_msg:
            continue
        try:
            res = run_agent(user_msg, session_id=session_id, customer_id=customer_id)
            print(f"Agent [{res['status']}]: {res['answer']}")
            if res["citations"]:
                print(f"Trích dẫn: {', '.join(res['citations'])}")
        except NotImplementedError as exc:
            print(f"[Chưa hoàn thiện] {exc}")


if __name__ == "__main__":
    main()
