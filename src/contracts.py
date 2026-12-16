"""Interface contracts dùng chung để 4 thành viên phát triển và test song song."""

from pathlib import Path
from typing import Any, Literal, Optional, TypedDict

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = PROJECT_ROOT / "data"
DOCS_DIR = PROJECT_ROOT / "docs"
SKILLS_DIR = PROJECT_ROOT / "skills"
EVAL_DIR = PROJECT_ROOT / "eval"
RUNS_DIR = PROJECT_ROOT / "runs"

ToolPermissionLevel = Literal[0, 1, 2, 3]

TOOL_PERMISSIONS: dict[str, ToolPermissionLevel] = {
    "lookup_order": 0,
    "check_inventory": 0,
    "search_policy": 0,
    "create_ticket": 1,
    "save_customer_fact": 1,
    "update_ticket_note": 2,
    "execute_refund_or_return": 3,
}


class ToolResult(TypedDict, total=False):
    """Chuẩn kết quả trả về cho mọi Tool (F4: lỗi phải có ok, error, hint)."""

    ok: bool
    data: Any
    error: str
    hint: str


class GuardDecision(TypedDict):
    """Kết quả kiểm tra Prompt Injection (F8)."""

    allowed: bool
    reason: str
    risk_type: Optional[str]


class RetrievalChunk(TypedDict):
    """Đoạn tài liệu chính sách trích xuất từ RAG kèm mã [doc#n] (F6)."""

    doc_id: str
    source_file: str
    content: str
    score: float


class VerifierResult(TypedDict):
    """Kết quả kiểm duyệt câu trả lời trước khi gửi khách (F10)."""

    approved: bool
    reason: str
    handoff: bool
    revised_answer: Optional[str]


class MemoryFact(TypedDict):
    """Fact nhớ đa phiên về khách hàng, bắt buộc có nguồn và ngày (F3)."""

    fact: str
    source: str
    date: str


class AgentResponse(TypedDict):
    """Chuẩn đầu ra duy nhất của run_agent() cho CLI và Eval."""

    session_id: str
    customer_id: Optional[str]
    intent: str
    answer: str
    citations: list[str]
    status: Literal["completed", "awaiting_approval", "blocked", "handoff", "error"]
    thread_id: Optional[str]
    trace_path: str
