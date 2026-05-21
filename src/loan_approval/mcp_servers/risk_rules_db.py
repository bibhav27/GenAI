"""RiskRulesDB MCP server — exposes risk thresholds and anomaly detection."""
from __future__ import annotations

import sqlite3
from typing import Any

from fastmcp import FastMCP

from loan_approval.config import RISK_RULES_DB

mcp = FastMCP(name="RiskRulesDB")


def _conn() -> sqlite3.Connection:
    conn = sqlite3.connect(RISK_RULES_DB)
    conn.row_factory = sqlite3.Row
    return conn


@mcp.tool
def get_thresholds() -> dict[str, Any]:
    """Return the active credit-score, DTI and loan-to-income thresholds."""
    with _conn() as conn:
        row = conn.execute("SELECT * FROM thresholds WHERE id = 1").fetchone()
    return dict(row)


@mcp.tool
def score_dti(
    income: float, existing_liabilities: float, loan_amount: float, tenure_months: int
) -> dict[str, Any]:
    """Compute DTI as (existing_liabilities + estimated new EMI) / monthly_income.

    EMI is approximated with a flat 12% annual interest schedule for demo purposes.
    Returns the DTI plus a risk level relative to current thresholds.
    """
    monthly_income = max(income / 12.0, 1.0)
    annual_rate = 0.12
    monthly_rate = annual_rate / 12.0
    n = tenure_months
    if monthly_rate == 0:
        emi = loan_amount / n
    else:
        emi = loan_amount * monthly_rate * (1 + monthly_rate) ** n / ((1 + monthly_rate) ** n - 1)
    monthly_liabilities = existing_liabilities / 12.0
    dti = round((monthly_liabilities + emi) / monthly_income, 4)

    thresholds = get_thresholds()
    if dti <= thresholds["approve_dti_max"]:
        level = "Low"
    elif dti >= thresholds["reject_dti_min"]:
        level = "High"
    else:
        level = "Medium"
    return {"dti": dti, "estimated_emi": round(emi, 2), "risk_level": level}


@mcp.tool
def detect_anomalies(application: dict[str, Any]) -> dict[str, Any]:
    """Run a small set of heuristic anomaly checks against the application."""
    anomalies: list[str] = []
    income = float(application.get("income", 0) or 0)
    loan_amount = float(application.get("loan_amount", 0) or 0)
    tenure = int(application.get("tenure_months", 0) or 0)

    thresholds = get_thresholds()
    max_ratio = thresholds["loan_to_income_max"]
    if income > 0 and loan_amount / income > max_ratio:
        anomalies.append(
            f"loan-to-income ratio {loan_amount/income:.1f}× exceeds policy max {max_ratio}×"
        )
    if tenure > 360:
        anomalies.append(f"tenure {tenure} months exceeds policy max 360")
    if loan_amount > 0 and tenure < 6:
        anomalies.append("tenure under 6 months is unusual for a personal loan")
    if income <= 0:
        anomalies.append("non-positive declared income")
    return {"anomalies": anomalies}


@mcp.tool
def credit_risk_level(credit_score: int) -> dict[str, Any]:
    """Classify a credit score against the configured thresholds."""
    thresholds = get_thresholds()
    if credit_score >= thresholds["approve_credit_min"]:
        level = "Low"
    elif credit_score <= thresholds["reject_credit_max"]:
        level = "High"
    else:
        level = "Medium"
    return {"credit_score": credit_score, "risk_level": level}


@mcp.tool
def loan_amount_risk(loan_amount: float, income: float) -> dict[str, Any]:
    """Classify a loan-amount-to-income ratio into a risk level."""
    if income <= 0:
        return {"ratio": None, "risk_level": "High"}
    ratio = loan_amount / income
    if ratio <= 5:
        level = "Low"
    elif ratio <= 10:
        level = "Medium"
    else:
        level = "High"
    return {"ratio": round(ratio, 2), "risk_level": level}


if __name__ == "__main__":
    mcp.run()
