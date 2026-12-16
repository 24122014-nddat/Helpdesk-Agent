"""Kiểm tra nhanh cấu trúc thư mục và khả năng import các module khung sau khi clone."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src import contracts, llm_client, memory, schemas, skill_loader, triage, verifier  # noqa: E402
from src.rag import citation_checker, eval_retrieval, retriever  # noqa: E402
from src.security import audit_log, injection_guard  # noqa: E402
from src.tools import TOOL_REGISTRY, order_tools, refund_tools, ticket_tools  # noqa: E402
from src.workflow import refund_workflow  # noqa: E402


def main() -> None:
    expected_dirs = [
        contracts.DATA_DIR,
        contracts.DOCS_DIR,
        contracts.SKILLS_DIR / "return-exchange" / "scripts",
        contracts.EVAL_DIR,
        contracts.RUNS_DIR,
    ]
    for path in expected_dirs:
        assert path.is_dir(), f"Thiếu thư mục: {path}"

    expected_files = [
        contracts.DATA_DIR / "orders.json",
        contracts.DATA_DIR / "inventory.json",
        contracts.DATA_DIR / "tickets.json",
        contracts.DATA_DIR / "refunds.json",
        contracts.DATA_DIR / "memory.json",
        contracts.EVAL_DIR / "cases.json",
        contracts.EVAL_DIR / "golden_set.json",
        contracts.SKILLS_DIR / "return-exchange" / "SKILL.md",
    ]
    for path in expected_files:
        assert path.is_file(), f"Thiếu file: {path}"

    sample = schemas.IntentClassification(
        intent="track_order", order_id=" #sv1001 ", phone="0900 123 456"
    )
    assert sample.order_id == "SV1001" and sample.phone == "0900123456"
    assert set(TOOL_REGISTRY.keys()) == {
        "lookup_order",
        "check_inventory",
        "create_ticket",
        "execute_refund_or_return",
    }
    _ = (
        llm_client,
        memory,
        skill_loader,
        triage,
        verifier,
        citation_checker,
        eval_retrieval,
        retriever,
        audit_log,
        injection_guard,
        order_tools,
        refund_tools,
        ticket_tools,
        refund_workflow,
    )
    print("SCAFFOLD_OK")


if __name__ == "__main__":
    main()
