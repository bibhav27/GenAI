"""DecisionSynthesis MCP server — wraps the LLM (or rule fallback) as an MCP tool."""
from __future__ import annotations

from typing import Any

from fastmcp import FastMCP

from loan_approval.llm import synthesize_decision
from loan_approval.schemas import LoanApplication, ProfileResult, RiskResult

mcp = FastMCP(name="DecisionSynthesis")


@mcp.tool
def classify(
    application: dict[str, Any], profile: dict[str, Any], risk: dict[str, Any]
) -> dict[str, Any]:
    """Synthesize a loan decision from profile + risk assessments.

    Internally invokes Claude Sonnet 4.6 with forced-tool-use structured output
    when ANTHROPIC_API_KEY is configured; otherwise a transparent rule engine
    produces an equivalent decision payload.
    """
    app = LoanApplication.model_validate(application)
    prof = ProfileResult.model_validate(profile)
    rsk = RiskResult.model_validate(risk)
    decision = synthesize_decision(app, prof, rsk)
    return decision.model_dump()


if __name__ == "__main__":
    mcp.run()
