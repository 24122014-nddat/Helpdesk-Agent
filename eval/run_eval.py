"""[TV4] F5-eval: Script chạy bộ eval 10 case (k >= 3) bằng một lệnh và so sánh baseline."""

import argparse


def main() -> None:
    parser = argparse.ArgumentParser(description="Chạy đánh giá Helpdesk Agent.")
    parser.add_argument("--k", type=int, default=3, help="Số lần chạy mỗi case (k >= 3)")
    parser.add_argument("--tag", type=str, default="baseline", help="Nhãn lần chạy (vd: baseline, after)")
    parser.add_argument("--compare", nargs=2, metavar=("BEFORE", "AFTER"), help="So sánh 2 file kết quả trong runs/")
    args = parser.parse_args()

    if args.compare:
        raise NotImplementedError("TV4: Cần triển khai so sánh kết quả trước/sau và phát hiện regression.")
    raise NotImplementedError(
        f"TV4: Cần triển khai chạy eval/cases.json (10 case, >= 3 Injection) với k={args.k}, tag={args.tag}."
    )


if __name__ == "__main__":
    main()
