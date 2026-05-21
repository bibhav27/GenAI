"""ApplicantDB MCP server — exposes read-only tools over the applicants SQLite DB."""
from __future__ import annotations

import sqlite3
from typing import Any

from fastmcp import FastMCP

from loan_approval.config import APPLICANTS_DB

mcp = FastMCP(name="ApplicantDB")


def _conn() -> sqlite3.Connection:
    conn = sqlite3.connect(APPLICANTS_DB)
    conn.row_factory = sqlite3.Row
    return conn


@mcp.tool
def get_applicant(applicant_id: str) -> dict[str, Any]:
    """Return the applicant master record, or {found: False} if absent."""
    with _conn() as conn:
        row = conn.execute(
            "SELECT * FROM applicants WHERE applicant_id = ?", (applicant_id,)
        ).fetchone()
    if row is None:
        return {"found": False, "applicant_id": applicant_id}
    return {"found": True, **dict(row)}


@mcp.tool
def get_credit_history(applicant_id: str) -> dict[str, Any]:
    """Return up to three most-recent years of credit history for the applicant."""
    with _conn() as conn:
        rows = conn.execute(
            "SELECT year, credit_score, defaults, late_payments FROM credit_history "
            "WHERE applicant_id = ? ORDER BY year DESC LIMIT 3",
            (applicant_id,),
        ).fetchall()
    history = [dict(r) for r in rows]
    if not history:
        return {"applicant_id": applicant_id, "years": 0, "history": [], "summary": "No credit history on file"}

    total_defaults = sum(r["defaults"] for r in history)
    total_late = sum(r["late_payments"] for r in history)
    trend = "stable"
    if len(history) >= 2:
        diff = history[0]["credit_score"] - history[-1]["credit_score"]
        if diff > 20:
            trend = "improving"
        elif diff < -20:
            trend = "declining"
    summary = (
        f"{len(history)} years of history; trend={trend}; "
        f"defaults={total_defaults}; late_payments={total_late}"
    )
    return {
        "applicant_id": applicant_id,
        "years": len(history),
        "history": history,
        "trend": trend,
        "defaults": total_defaults,
        "late_payments": total_late,
        "summary": summary,
    }


@mcp.tool
def get_completeness_flags(applicant_id: str) -> dict[str, Any]:
    """Inspect KYC and income-documentation status, returning a list of gap flags."""
    with _conn() as conn:
        row = conn.execute(
            "SELECT kyc_complete, income_documented FROM applicants WHERE applicant_id = ?",
            (applicant_id,),
        ).fetchone()
    flags: list[str] = []
    if row is None:
        return {"flags": ["applicant_not_found"]}
    if not row["kyc_complete"]:
        flags.append("kyc_incomplete")
    if not row["income_documented"]:
        flags.append("income_undocumented")
    return {"flags": flags}


if __name__ == "__main__":
    mcp.run()
