"""FastAPI gateway — receives loan applications and runs the LangGraph workflow."""
from __future__ import annotations

import logging
import sqlite3
from typing import Any

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from loan_approval.config import CASES_DB, llm_enabled
from loan_approval.orchestrator.graph import run_loan_workflow
from loan_approval.schemas import (
    ActionResult,
    DecisionResult,
    LoanApplication,
    ProfileResult,
    RiskResult,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("gateway")

app = FastAPI(title="Loan Approval Gateway", version="0.1.0")


class DecisionResponse(BaseModel):
    decision: DecisionResult
    profile: ProfileResult
    risk: RiskResult
    action: ActionResult
    llm_mode: str


@app.get("/healthz")
def healthz() -> dict[str, Any]:
    return {"status": "ok", "llm_enabled": llm_enabled()}


@app.post("/applications", response_model=DecisionResponse)
async def submit_application(application: LoanApplication) -> DecisionResponse:
    log.info("Received application for %s", application.applicant_id)
    state = await run_loan_workflow(application)

    missing = [k for k in ("profile", "risk", "decision", "action") if k not in state]
    if missing:
        raise HTTPException(status_code=500, detail=f"Workflow incomplete; missing: {missing}")

    return DecisionResponse(
        decision=state["decision"],
        profile=state["profile"],
        risk=state["risk"],
        action=state["action"],
        llm_mode="llm" if llm_enabled() else "rules",
    )


@app.get("/applications/{case_id}")
def get_case(case_id: str) -> dict[str, Any]:
    conn = sqlite3.connect(CASES_DB)
    conn.row_factory = sqlite3.Row
    try:
        row = conn.execute("SELECT * FROM cases WHERE case_id = ?", (case_id,)).fetchone()
    finally:
        conn.close()
    if row is None:
        raise HTTPException(status_code=404, detail=f"Case {case_id} not found")
    case = dict(row)
    import json

    case["key_factors"] = json.loads(case["key_factors"] or "[]")
    return case
