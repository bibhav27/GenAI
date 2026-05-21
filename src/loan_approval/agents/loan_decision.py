"""Loan Decision Agent — talks to the DecisionSynthesis MCP server."""
from __future__ import annotations

from loan_approval.agents.base import call_tool
from loan_approval.mcp_servers import decision_synthesis
from loan_approval.schemas import DecisionResult, LoanApplication, ProfileResult, RiskResult


async def run(
    application: LoanApplication, profile: ProfileResult, risk: RiskResult
) -> DecisionResult:
    payload = await call_tool(
        decision_synthesis.mcp,
        "classify",
        application=application.model_dump(mode="json"),
        profile=profile.model_dump(mode="json"),
        risk=risk.model_dump(mode="json"),
    )
    return DecisionResult.model_validate(payload)
