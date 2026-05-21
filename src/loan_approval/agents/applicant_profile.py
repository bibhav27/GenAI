"""Applicant Profile Agent — talks to the ApplicantDB MCP server."""
from __future__ import annotations

from loan_approval.agents.base import call_tool
from loan_approval.mcp_servers import applicant_db
from loan_approval.schemas import LoanApplication, ProfileResult


def _income_stability_score(employment_type: str, history_years: int, defaults: int) -> float:
    base = {
        "Salaried": 0.85,
        "Self-employed": 0.6,
        "Contract": 0.55,
        "Unemployed": 0.1,
    }.get(employment_type, 0.5)
    base += min(0.1, 0.03 * history_years)
    base -= 0.15 * defaults
    return round(max(0.0, min(1.0, base)), 3)


def _employment_risk(employment_type: str) -> str:
    return {
        "Salaried": "Low",
        "Self-employed": "Medium",
        "Contract": "Medium",
        "Unemployed": "High",
    }.get(employment_type, "Medium")


async def run(application: LoanApplication) -> ProfileResult:
    applicant = await call_tool(
        applicant_db.mcp, "get_applicant", applicant_id=application.applicant_id
    )
    history = await call_tool(
        applicant_db.mcp, "get_credit_history", applicant_id=application.applicant_id
    )
    completeness = await call_tool(
        applicant_db.mcp, "get_completeness_flags", applicant_id=application.applicant_id
    )

    if not applicant.get("found", False):
        return ProfileResult(
            income_stability_score=0.0,
            employment_risk="High",
            credit_history_summary="Applicant record not found in master DB",
            completeness_flags=["applicant_not_found"],
            applicant_found=False,
        )

    return ProfileResult(
        income_stability_score=_income_stability_score(
            applicant["employment_type"], history.get("years", 0), history.get("defaults", 0)
        ),
        employment_risk=_employment_risk(applicant["employment_type"]),
        credit_history_summary=history.get("summary", "No credit history on file"),
        completeness_flags=completeness.get("flags", []),
        applicant_found=True,
    )
