"""Financial Risk Analysis Agent — talks to the RiskRulesDB MCP server."""
from __future__ import annotations

from loan_approval.agents.base import call_tool
from loan_approval.mcp_servers import risk_rules_db
from loan_approval.schemas import LoanApplication, ProfileResult, RiskResult


async def run(application: LoanApplication, profile: ProfileResult) -> RiskResult:
    dti = await call_tool(
        risk_rules_db.mcp,
        "score_dti",
        income=application.income,
        existing_liabilities=application.existing_liabilities,
        loan_amount=application.loan_amount,
        tenure_months=application.tenure_months,
    )
    credit = await call_tool(
        risk_rules_db.mcp, "credit_risk_level", credit_score=application.credit_score
    )
    loan_risk = await call_tool(
        risk_rules_db.mcp,
        "loan_amount_risk",
        loan_amount=application.loan_amount,
        income=application.income,
    )
    anomalies_payload = await call_tool(
        risk_rules_db.mcp, "detect_anomalies", application=application.model_dump(mode="json")
    )
    anomalies: list[str] = list(anomalies_payload.get("anomalies", []))

    if profile.completeness_flags:
        anomalies.append("documentation gaps: " + ", ".join(profile.completeness_flags))

    reasoning = (
        f"DTI={dti['dti']:.2f} (estimated EMI {dti['estimated_emi']:.2f}; "
        f"risk_level={dti['risk_level']}). "
        f"Credit risk level={credit['risk_level']} for score {credit['credit_score']}. "
        f"Loan-to-income ratio={loan_risk['ratio']} (risk_level={loan_risk['risk_level']}). "
        f"Anomalies: {anomalies or 'none'}."
    )

    return RiskResult(
        debt_to_income_ratio=dti["dti"],
        credit_score_risk_level=credit["risk_level"],
        loan_amount_risk=loan_risk["risk_level"],
        anomalies=anomalies,
        reasoning=reasoning,
    )
