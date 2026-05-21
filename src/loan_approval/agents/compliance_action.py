"""Compliance & Action Orchestrator Agent — talks to NotificationSystem MCP server."""
from __future__ import annotations

from datetime import datetime

from loan_approval.agents.base import call_tool
from loan_approval.mcp_servers import notification_system
from loan_approval.schemas import ActionResult, DecisionResult, LoanApplication


_ACTION_MAP = {
    "Approved": "Approve loan and dispatch sanction letter",
    "Rejected": "Reject application and dispatch reason-of-rejection notice",
    "Requires Manual Review": "Route to senior loan officer queue",
}


async def run(application: LoanApplication, decision: DecisionResult) -> ActionResult:
    case = await call_tool(
        notification_system.mcp,
        "create_case",
        decision=decision.model_dump(mode="json"),
        application=application.model_dump(mode="json"),
    )
    notice = await call_tool(
        notification_system.mcp,
        "send_notification",
        case_id=case["case_id"],
        classification=decision.classification,
        applicant_id=application.applicant_id,
    )

    summary = (
        f"{decision.classification} for {application.applicant_id} "
        f"(risk={decision.risk_score:.2f}, confidence={decision.confidence:.2f}). "
        f"Notification: {notice['message']}"
    )

    return ActionResult(
        action_taken=_ACTION_MAP.get(decision.classification, "No action mapped"),
        notification_sent=bool(notice.get("delivered", False)),
        case_id=case["case_id"],
        timestamp=datetime.fromisoformat(case["timestamp"].rstrip("Z")),
        summary=summary,
    )
