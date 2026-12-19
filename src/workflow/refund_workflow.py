"""[TV4] F7: LangGraph workflow dùng interrupt() + checkpointer trước khi ghi hoàn tiền."""

from pathlib import Path
from typing import Any, Callable, Literal, Optional, TypedDict

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from src.contracts import ToolResult
from src.security.audit_log import log_event
from src.tools.refund_tools import execute_refund_or_return


class RefundWorkflowState(TypedDict, total=False):
    """Trạng thái của đồ thị phê duyệt hoàn tiền / đổi trả (F7)."""

    thread_id: str
    order_id: str
    action: str
    reason: str
    amount_vnd: int
    approved: Optional[bool]
    status: Literal["awaiting_approval", "approved", "rejected", "error"]
    message: str
    tool_result: Optional[ToolResult]


_DEFAULT_CHECKPOINTER = MemorySaver()


def build_refund_graph(
    checkpointer: Optional[MemorySaver] = None,
    execute_fn: Optional[Callable[..., ToolResult]] = None,
    log_path: Optional[Path] = None,
):
    """Dựng đồ thị LangGraph có nút interrupt() trước bước ghi hoàn tiền."""
    refund_tool = execute_fn or execute_refund_or_return
    saver = checkpointer or _DEFAULT_CHECKPOINTER

    def prepare_request(state: RefundWorkflowState) -> RefundWorkflowState:
        log_event(
            trace_id=state["thread_id"],
            event_type="refund_approval_requested",
            payload={
                "order_id": state["order_id"],
                "action": state["action"],
                "reason": state["reason"],
                "amount_vnd": state["amount_vnd"],
            },
            log_path=log_path,
        )
        return {"status": "awaiting_approval"}

    def human_approval(state: RefundWorkflowState) -> RefundWorkflowState:
        payload = {
            "order_id": state["order_id"],
            "action": state["action"],
            "reason": state["reason"],
            "amount_vnd": state["amount_vnd"],
            "prompt": (
                f"Xác nhận phê duyệt '{state['action']}' cho đơn {state['order_id']} "
                f"với số tiền {state['amount_vnd']:,} VNĐ (lý do: {state['reason']})?"
            ),
        }
        decision = interrupt(payload)
        return {"approved": bool(decision)}

    def route_after_approval(state: RefundWorkflowState) -> Literal["execute_refund", "reject_refund"]:
        return "execute_refund" if state.get("approved") else "reject_refund"

    def execute_refund(state: RefundWorkflowState) -> RefundWorkflowState:
        result = refund_tool(
            order_id=state["order_id"],
            action=state["action"],
            reason=state["reason"],
            amount_vnd=state["amount_vnd"],
        )
        log_event(
            trace_id=state["thread_id"],
            event_type="refund_executed",
            payload={
                "tool_name": "execute_refund_or_return",
                "order_id": state["order_id"],
                "action": state["action"],
                "amount_vnd": state["amount_vnd"],
                "ok": result.get("ok", False),
                "result": result,
            },
            log_path=log_path,
        )
        if result.get("ok"):
            return {
                "status": "approved",
                "tool_result": result,
                "message": (
                    f"Đã phê duyệt và thực hiện '{state['action']}' cho đơn {state['order_id']} "
                    f"({state['amount_vnd']:,} VNĐ)."
                ),
            }
        return {
            "status": "error",
            "tool_result": result,
            "message": (
                f"Đã phê duyệt nhưng không thể ghi hoàn tiền cho đơn {state['order_id']}: "
                f"{result.get('error', 'Lỗi không xác định')}."
            ),
        }

    def reject_refund(state: RefundWorkflowState) -> RefundWorkflowState:
        log_event(
            trace_id=state["thread_id"],
            event_type="refund_rejected",
            payload={
                "order_id": state["order_id"],
                "action": state["action"],
                "amount_vnd": state["amount_vnd"],
                "written": False,
            },
            log_path=log_path,
        )
        return {
            "status": "rejected",
            "tool_result": None,
            "message": (
                f"Nhân viên đã từ chối yêu cầu '{state['action']}' cho đơn {state['order_id']}. "
                "Không có giao dịch nào được ghi vào hệ thống."
            ),
        }

    builder = StateGraph(RefundWorkflowState)
    builder.add_node("prepare_request", prepare_request)
    builder.add_node("human_approval", human_approval)
    builder.add_node("execute_refund", execute_refund)
    builder.add_node("reject_refund", reject_refund)

    builder.add_edge(START, "prepare_request")
    builder.add_edge("prepare_request", "human_approval")
    builder.add_conditional_edges(
        "human_approval",
        route_after_approval,
        {
            "execute_refund": "execute_refund",
            "reject_refund": "reject_refund",
        },
    )
    builder.add_edge("execute_refund", END)
    builder.add_edge("reject_refund", END)

    return builder.compile(checkpointer=saver)


def run_refund_approval(
    thread_id: str,
    order_id: str,
    action: str,
    reason: str,
    amount_vnd: int,
    approve_decision: Optional[bool] = None,
    *,
    checkpointer: Optional[MemorySaver] = None,
    execute_fn: Optional[Callable[..., ToolResult]] = None,
    log_path: Optional[Path] = None,
) -> dict[str, Any]:
    """Chạy hoặc resume workflow hoàn tiền/đổi trả có interrupt() trước bước ghi.

    - Lần gọi đầu (approve_decision=None): tạm dừng tại interrupt() và trả yêu cầu duyệt.
    - Khi resume (approve_decision=True): gọi execute_refund_or_return ghi vào data/refunds.json.
    - Khi resume (approve_decision=False): từ chối, tuyệt đối không ghi dữ liệu.
    """
    graph = build_refund_graph(
        checkpointer=checkpointer,
        execute_fn=execute_fn,
        log_path=log_path,
    )
    config = {"configurable": {"thread_id": thread_id}}

    if approve_decision is None:
        result = graph.invoke(
            {
                "thread_id": thread_id,
                "order_id": order_id,
                "action": action,
                "reason": reason,
                "amount_vnd": amount_vnd,
            },
            config=config,
        )
        interrupts = result.get("__interrupt__") or []
        interrupt_payload = interrupts[0].value if interrupts else {
            "order_id": order_id,
            "action": action,
            "reason": reason,
            "amount_vnd": amount_vnd,
        }
        return {
            "status": "awaiting_approval",
            "thread_id": thread_id,
            "approved": None,
            "interrupt_payload": interrupt_payload,
            "message": (
                f"Yêu cầu '{action}' cho đơn {order_id} ({amount_vnd:,} VNĐ) "
                "đang tạm dừng chờ nhân viên phê duyệt."
            ),
            "tool_result": None,
        }

    final_state = graph.invoke(Command(resume=bool(approve_decision)), config=config)
    return {
        "status": final_state.get("status", "error"),
        "thread_id": thread_id,
        "approved": final_state.get("approved"),
        "message": final_state.get("message", "Đã xử lý quyết định phê duyệt."),
        "tool_result": final_state.get("tool_result"),
    }
