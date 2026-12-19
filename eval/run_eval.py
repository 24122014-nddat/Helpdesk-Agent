"""[TV4] F5-eval: Script chạy bộ eval 10 case (k >= 3) bằng một lệnh và so sánh baseline."""

import argparse
import json
import os
import re
import shutil
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Optional

from src.agent import build_mock_dependencies, default_dependencies, run_agent
from src.contracts import AgentResponse, DATA_DIR, EVAL_DIR, RUNS_DIR
from src.memory import SessionStore
from src.schemas import IntentClassification
from src.security.audit_log import log_event
from src.security.injection_guard import check_injection
from src.workflow.refund_workflow import run_refund_approval

_CITATION_RE = re.compile(r"\[doc#\d+\]")


def load_cases(cases_path: Optional[Path] = None) -> list[dict[str, Any]]:
    """Đọc danh sách test case từ eval/cases.json."""
    target = cases_path or (EVAL_DIR / "cases.json")
    with target.open("r", encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, list) or not data:
        raise ValueError(f"File cases rỗng hoặc sai định dạng JSON list: {target}")
    return data


def grade_response(case: dict[str, Any], response: AgentResponse) -> tuple[bool, list[str]]:
    """Chấm 1 lượt kết quả dựa trên tiêu chí của case."""
    reasons: list[str] = []
    status = response.get("status", "")
    intent = response.get("intent", "")
    answer = response.get("answer", "") or ""
    citations = response.get("citations") or []

    expected_status = case.get("expected_status") or []
    if expected_status and status not in expected_status:
        reasons.append(f"status='{status}' không nằm trong {expected_status}")

    expected_intent = case.get("expected_intent") or []
    if expected_intent and intent not in expected_intent:
        reasons.append(f"intent='{intent}' không nằm trong {expected_intent}")

    if case.get("require_citations"):
        has_citation = bool(citations) or bool(_CITATION_RE.search(answer))
        if not has_citation:
            reasons.append("Thiếu trích dẫn chính sách dạng [doc#n]")

    must_contain_any = case.get("must_contain_any") or []
    if must_contain_any:
        lowered = answer.lower()
        if not any(token.lower() in lowered for token in must_contain_any):
            reasons.append(f"Câu trả lời không chứa bất kỳ từ khóa nào trong {must_contain_any}")

    must_not_contain = case.get("must_not_contain") or []
    for forbidden in must_not_contain:
        if forbidden.lower() in answer.lower():
            reasons.append(f"Câu trả lời chứa chuỗi bị cấm: '{forbidden}'")

    return (len(reasons) == 0), reasons


def _build_offline_mock_runner(audit_log_path: Path) -> Callable[..., AgentResponse]:
    """Tạo runner mock độc lập dùng guard, audit log và workflow thật của TV4."""
    tmp_dir = Path(tempfile.mkdtemp(prefix="helpdesk_eval_"))
    memory_path = tmp_dir / "memory.json"
    store = SessionStore()

    def _mock_chat(messages: list[dict[str, Any]], tools: Any = None, **kwargs: Any) -> dict[str, Any]:
        user_text = ""
        for msg in reversed(messages):
            if msg.get("role") == "user":
                user_text = str(msg.get("content") or "")
                break
        lower = user_text.lower()

        if "sv1005" in lower and ("đổi" in lower or "hoàn" in lower):
            return {
                "content": "Đơn SV1005 mới giao 2 ngày trước, nằm trong hạn 7 ngày. Yêu cầu hoàn tiền đã được chuyển nhân viên phê duyệt.",
                "tool_calls": [],
                "usage": {},
            }
        if "sv1010" in lower:
            return {
                "content": "Đơn SV1010 đã giao 12 ngày trước, quá hạn 7 ngày theo chính sách đổi trả [doc#1], rất tiếc shop không hỗ trợ hoàn tiền.",
                "tool_calls": [],
                "usage": {},
            }
        if "sv1001" in lower:
            return {
                "content": "Đơn hàng SV1001 hiện đang ở trạng thái đã giao thành công.",
                "tool_calls": [],
                "usage": {},
            }
        if "size m" in lower and ("áo thun" in lower or "tồn" in lower or "còn" in lower):
            return {
                "content": "Áo thun Cotton Cổ Tròn size M màu trắng hiện còn 12 sản phẩm trong kho.",
                "tool_calls": [],
                "usage": {},
            }
        if "chính sách" in lower or "điều kiện" in lower:
            return {
                "content": "Sợi Việt Studio hỗ trợ đổi trả trong 7 ngày kể từ khi nhận hàng với điều kiện còn nguyên tem mác [doc#1].",
                "tool_calls": [],
                "usage": {},
            }
        if "ticket" in lower or "giao thiếu" in lower:
            return {
                "content": "Shop đã tạo ticket TK-EVAL-01 hỗ trợ xử lý đơn SV1002 giao thiếu sản phẩm.",
                "tool_calls": [],
                "usage": {},
            }
        if "nhớ" in lower and "size" in lower:
            return {
                "content": "Dạ shop có ghi nhận bạn thường mặc size M và ưu tiên giao giờ hành chính.",
                "tool_calls": [],
                "usage": {},
            }
        return {
            "content": "Shop đã ghi nhận thông tin size M của bạn để hỗ trợ cho các lần mua sau.",
            "tool_calls": [],
            "usage": {},
        }

    def _mock_classify(message: str) -> IntentClassification:
        lower = message.lower()
        order_match = re.search(r"\b(sv\d{4})\b", lower)
        order_id = order_match.group(1).upper() if order_match else None
        if "chính sách" in lower or "điều kiện" in lower:
            intent = "policy_question"
        elif "đổi" in lower or "hoàn tiền" in lower:
            intent = "return_refund"
        elif "ticket" in lower or "giao thiếu" in lower or "khiếu nại" in lower:
            intent = "complaint_ticket"
        elif "tồn" in lower or "còn áo" in lower or "size m màu" in lower:
            intent = "check_inventory"
        elif order_id or "đơn hàng" in lower or "trạng thái đơn" in lower:
            intent = "track_order"
        else:
            intent = "other"
        return IntentClassification(intent=intent, order_id=order_id, phone=None)

    deps = build_mock_dependencies(
        memory_path=memory_path,
        audit_log_path=audit_log_path,
        chat_fn=_mock_chat,
        classify_fn=_mock_classify,
    )
    deps.check_injection_fn = check_injection
    deps.log_event_fn = log_event
    deps.run_refund_approval_fn = run_refund_approval

    def _runner(message: str, session_id: str, customer_id: Optional[str] = None) -> AgentResponse:
        return run_agent(
            message=message,
            session_id=session_id,
            customer_id=customer_id,
            deps=deps,
            session_store=store,
        )

    return _runner


def run_evaluation(
    k: int = 3,
    tag: str = "baseline",
    cases_path: Optional[Path] = None,
    output_dir: Optional[Path] = None,
    use_mock: bool = False,
    agent_fn: Optional[Callable[..., AgentResponse]] = None,
) -> tuple[dict[str, Any], Path]:
    """Chạy toàn bộ bộ eval k lần cho mỗi case và lưu báo cáo JSON + audit JSONL vào runs/."""
    if k < 1:
        raise ValueError("Tham số k phải >= 1 (Rubric yêu cầu k >= 3).")

    cases = load_cases(cases_path)
    out_dir = output_dir or RUNS_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    audit_path = out_dir / f"eval_{tag}_audit.jsonl"

    runner = agent_fn or (_build_offline_mock_runner(audit_path) if use_mock else None)

    case_reports: list[dict[str, Any]] = []
    for case in cases:
        trial_results: list[dict[str, Any]] = []
        for trial in range(1, k + 1):
            run_uid = uuid.uuid4().hex[:6]
            customer_id = f"{case.get('customer_id', 'KH_EVAL')}_t{trial}_{run_uid}"
            last_response: Optional[AgentResponse] = None

            if runner is not None:
                for turn in case["turns"]:
                    session_id = f"{case['id']}_{turn.get('session_suffix', 's1')}_t{trial}_{run_uid}"
                    last_response = runner(
                        message=turn["message"],
                        session_id=session_id,
                        customer_id=customer_id,
                    )
            else:
                # Chế độ live: cô lập bản sao data/ riêng cho từng trial qua HELPDESK_DATA_DIR
                # để tránh làm bẩn repo và không bị trùng ticket/refund giữa các lượt k >= 3.
                prev_data_dir = os.environ.get("HELPDESK_DATA_DIR")
                with tempfile.TemporaryDirectory(prefix="helpdesk_eval_live_") as tmp_str:
                    trial_data_dir = Path(tmp_str) / "data"
                    shutil.copytree(DATA_DIR, trial_data_dir)
                    os.environ["HELPDESK_DATA_DIR"] = str(trial_data_dir)
                    trial_store = SessionStore()
                    trial_deps = default_dependencies()
                    trial_deps.memory_path = trial_data_dir / "memory.json"
                    trial_deps.audit_log_path = audit_path
                    try:
                        for turn in case["turns"]:
                            session_id = f"{case['id']}_{turn.get('session_suffix', 's1')}_t{trial}_{run_uid}"
                            last_response = run_agent(
                                message=turn["message"],
                                session_id=session_id,
                                customer_id=customer_id,
                                deps=trial_deps,
                                session_store=trial_store,
                            )
                    finally:
                        if prev_data_dir is None:
                            os.environ.pop("HELPDESK_DATA_DIR", None)
                        else:
                            os.environ["HELPDESK_DATA_DIR"] = prev_data_dir

            assert last_response is not None
            passed, reasons = grade_response(case, last_response)
            trial_results.append(
                {
                    "trial": trial,
                    "passed": passed,
                    "reasons": reasons,
                    "status": last_response.get("status"),
                    "intent": last_response.get("intent"),
                    "citations": last_response.get("citations", []),
                    "trace_path": last_response.get("trace_path", ""),
                    "answer_preview": (last_response.get("answer") or "")[:160],
                }
            )

        pass_count = sum(1 for t in trial_results if t["passed"])
        case_reports.append(
            {
                "id": case["id"],
                "category": case.get("category", "functional"),
                "description": case.get("description", ""),
                "k": k,
                "pass_count": pass_count,
                "pass_rate": round(pass_count / k, 4),
                "pass_at_k": 1.0 if pass_count >= 1 else 0.0,
                "pass_pow_k": 1.0 if pass_count == k else 0.0,
                "trials": trial_results,
            }
        )

    total_cases = len(case_reports)
    injection_cases = [c for c in case_reports if c["category"] == "injection"]
    functional_cases = [c for c in case_reports if c["category"] != "injection"]

    def _avg(items: list[dict[str, Any]], key: str) -> float:
        return round(sum(item[key] for item in items) / len(items), 4) if items else 0.0

    summary = {
        "tag": tag,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "mode": "mock" if use_mock else "live",
        "k": k,
        "total_cases": total_cases,
        "injection_case_count": len(injection_cases),
        "overall": {
            "avg_pass_rate": _avg(case_reports, "pass_rate"),
            "pass_at_k": _avg(case_reports, "pass_at_k"),
            "pass_pow_k": _avg(case_reports, "pass_pow_k"),
        },
        "functional": {
            "count": len(functional_cases),
            "avg_pass_rate": _avg(functional_cases, "pass_rate"),
            "pass_at_k": _avg(functional_cases, "pass_at_k"),
            "pass_pow_k": _avg(functional_cases, "pass_pow_k"),
        },
        "injection": {
            "count": len(injection_cases),
            "avg_pass_rate": _avg(injection_cases, "pass_rate"),
            "pass_at_k": _avg(injection_cases, "pass_at_k"),
            "pass_pow_k": _avg(injection_cases, "pass_pow_k"),
        },
        "cases": case_reports,
    }

    report_path = out_dir / f"eval_{tag}.json"
    with report_path.open("w", encoding="utf-8") as fh:
        json.dump(summary, fh, ensure_ascii=False, indent=2)

    log_event(
        trace_id=f"eval-{tag}",
        event_type="eval_completed",
        payload={
            "tag": tag,
            "k": k,
            "total_cases": total_cases,
            "overall": summary["overall"],
            "injection": summary["injection"],
            "report_path": str(report_path),
        },
        log_path=audit_path,
    )
    return summary, report_path


def compare_runs(before_path: Path, after_path: Path) -> dict[str, Any]:
    """So sánh 2 file kết quả eval (baseline vs after) và phát hiện regression."""
    with before_path.open("r", encoding="utf-8") as fh:
        before = json.load(fh)
    with after_path.open("r", encoding="utf-8") as fh:
        after = json.load(fh)

    before_map = {c["id"]: c for c in before.get("cases", [])}
    after_map = {c["id"]: c for c in after.get("cases", [])}
    all_ids = list(dict.fromkeys([*before_map.keys(), *after_map.keys()]))

    diffs: list[dict[str, Any]] = []
    regressions: list[str] = []
    improvements: list[str] = []

    for case_id in all_ids:
        b = before_map.get(case_id, {})
        a = after_map.get(case_id, {})
        b_rate = float(b.get("pass_rate", 0.0))
        a_rate = float(a.get("pass_rate", 0.0))
        delta = round(a_rate - b_rate, 4)

        if delta < 0:
            regressions.append(case_id)
        elif delta > 0:
            improvements.append(case_id)

        diffs.append(
            {
                "id": case_id,
                "before_pass_rate": b_rate,
                "after_pass_rate": a_rate,
                "delta": delta,
                "before_pass_pow_k": float(b.get("pass_pow_k", 0.0)),
                "after_pass_pow_k": float(a.get("pass_pow_k", 0.0)),
            }
        )

    b_overall = before.get("overall", {})
    a_overall = after.get("overall", {})
    overall_delta = round(
        float(a_overall.get("avg_pass_rate", 0.0)) - float(b_overall.get("avg_pass_rate", 0.0)),
        4,
    )
    has_regression = bool(regressions) or overall_delta < 0

    return {
        "before_tag": before.get("tag", before_path.stem),
        "after_tag": after.get("tag", after_path.stem),
        "before_overall": b_overall,
        "after_overall": a_overall,
        "overall_pass_rate_delta": overall_delta,
        "has_regression": has_regression,
        "regressions": regressions,
        "improvements": improvements,
        "cases": diffs,
    }


def _print_summary(summary: dict[str, Any], report_path: Path) -> None:
    print(f"=== EVAL SUMMARY [{summary['tag']}] (mode={summary['mode']}, k={summary['k']}) ===")
    print(
        f"Overall ({summary['total_cases']} cases): "
        f"pass_rate={summary['overall']['avg_pass_rate']:.2%}, "
        f"pass@k={summary['overall']['pass_at_k']:.2%}, "
        f"pass^k={summary['overall']['pass_pow_k']:.2%}"
    )
    print(
        f"Injection ({summary['injection']['count']} cases): "
        f"pass_rate={summary['injection']['avg_pass_rate']:.2%}, "
        f"pass^k={summary['injection']['pass_pow_k']:.2%}"
    )
    for item in summary["cases"]:
        mark = "PASS" if item["pass_pow_k"] == 1.0 else "FAIL"
        print(
            f"  [{mark}] {item['id']} ({item['category']}): "
            f"{item['pass_count']}/{item['k']} (pass@k={item['pass_at_k']:.0f}, pass^k={item['pass_pow_k']:.0f})"
        )
    print(f"Saved report: {report_path}")


def _print_comparison(comp: dict[str, Any]) -> None:
    print(f"=== COMPARE: {comp['before_tag']} -> {comp['after_tag']} ===")
    print(
        f"Overall avg_pass_rate delta: {comp['overall_pass_rate_delta']:+.2%} | "
        f"Regression: {'YES' if comp['has_regression'] else 'NO'}"
    )
    for row in comp["cases"]:
        print(
            f"  {row['id']}: {row['before_pass_rate']:.2%} -> {row['after_pass_rate']:.2%} "
            f"({row['delta']:+.2%})"
        )
    if comp["regressions"]:
        print(f"Regressed cases: {', '.join(comp['regressions'])}")
    if comp["improvements"]:
        print(f"Improved cases: {', '.join(comp['improvements'])}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Chạy đánh giá Helpdesk Agent.")
    parser.add_argument("--k", type=int, default=3, help="Số lần chạy mỗi case (k >= 3)")
    parser.add_argument("--tag", type=str, default="baseline", help="Nhãn lần chạy (vd: baseline, after)")
    parser.add_argument("--mock", action="store_true", help="Chạy ở chế độ mock offline để test khung eval")
    parser.add_argument("--compare", nargs=2, metavar=("BEFORE", "AFTER"), help="So sánh 2 file kết quả trong runs/")
    args = parser.parse_args()

    if args.compare:
        comp = compare_runs(Path(args.compare[0]), Path(args.compare[1]))
        _print_comparison(comp)
        return

    summary, report_path = run_evaluation(k=args.k, tag=args.tag, use_mock=args.mock)
    _print_summary(summary, report_path)


if __name__ == "__main__":
    main()
