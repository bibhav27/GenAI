"""NotificationSystem MCP server — persists case records and simulates notifications."""
from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime
from typing import Any

from fastmcp import FastMCP

from loan_approval.config import CASES_DB

mcp = FastMCP(name="NotificationSystem")


def _conn() -> sqlite3.Connection:
    conn = sqlite3.connect(CASES_DB)
    conn.row_factory = sqlite3.Row
    return conn


@mcp.tool
def create_case(decision: dict[str, Any], application: dict[str, Any]) -> dict[str, Any]:
    """Persist the decision as a case and return its case_id + timestamp."""
    case_id = f"CASE-{uuid.uuid4().hex[:10].upper()}"
    now = datetime.utcnow().isoformat() + "Z"
    with _conn() as conn:
        conn.execute(
            """
            INSERT INTO cases
                (case_id, applicant_id, classification, risk_score, confidence,
                 explanation, key_factors, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                case_id,
                application.get("applicant_id", "UNKNOWN"),
                decision["classification"],
                float(decision["risk_score"]),
                float(decision["confidence"]),
                decision.get("explanation", ""),
                json.dumps(decision.get("key_factors", [])),
                now,
            ),
        )
    return {"case_id": case_id, "timestamp": now}


@mcp.tool
def send_notification(case_id: str, classification: str, applicant_id: str) -> dict[str, Any]:
    """Simulate dispatching a notification to the applicant. Returns a delivery receipt."""
    channel = "email"
    body = {
        "Approved": "Congratulations — your loan has been approved.",
        "Rejected": "We regret to inform you that your loan was not approved at this time.",
        "Requires Manual Review": "Your application is under review by a loan officer.",
    }.get(classification, "Your application status has been updated.")
    return {
        "case_id": case_id,
        "applicant_id": applicant_id,
        "channel": channel,
        "delivered": True,
        "message": body,
    }


@mcp.tool
def get_case(case_id: str) -> dict[str, Any]:
    """Look up a stored case by id."""
    with _conn() as conn:
        row = conn.execute("SELECT * FROM cases WHERE case_id = ?", (case_id,)).fetchone()
    if row is None:
        return {"found": False, "case_id": case_id}
    case = dict(row)
    case["key_factors"] = json.loads(case["key_factors"] or "[]")
    case["found"] = True
    return case


if __name__ == "__main__":
    mcp.run()
