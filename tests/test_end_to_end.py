"""End-to-end test: run the LangGraph workflow against seeded SQLite data."""
from __future__ import annotations

import os
import sys
from datetime import datetime
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from loan_approval.db.seed import main as run_seed  # noqa: E402
from loan_approval.orchestrator.graph import run_loan_workflow  # noqa: E402
from loan_approval.schemas import LoanApplication  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def _seed_dbs():
    # Force the rule-based path so tests are deterministic regardless of API key state.
    os.environ.pop("ANTHROPIC_API_KEY", None)
    run_seed()


def _app(**overrides) -> LoanApplication:
    base = dict(
        applicant_id="APP-1001",
        age=34,
        income=180_000,
        employment_type="Salaried",
        credit_score=790,
        loan_amount=100_000,
        tenure_months=36,
        existing_liabilities=20_000,
        location="Bangalore",
        application_timestamp=datetime.utcnow(),
    )
    base.update(overrides)
    return LoanApplication(**base)


@pytest.mark.asyncio
async def test_strong_applicant_is_approved():
    state = await run_loan_workflow(_app())
    assert state["decision"].classification == "Approved"
    assert state["profile"].employment_risk == "Low"
    assert state["risk"].debt_to_income_ratio < 0.4
    assert state["action"].notification_sent is True
    assert state["action"].case_id.startswith("CASE-")


@pytest.mark.asyncio
async def test_weak_applicant_is_rejected():
    state = await run_loan_workflow(
        _app(
            applicant_id="APP-1003",
            age=28,
            income=32_000,
            employment_type="Contract",
            credit_score=540,
            loan_amount=300_000,
            tenure_months=48,
            existing_liabilities=25_000,
            location="Hyderabad",
        )
    )
    assert state["decision"].classification == "Rejected"
    assert state["action"].case_id.startswith("CASE-")


@pytest.mark.asyncio
async def test_borderline_applicant_requires_review():
    state = await run_loan_workflow(
        _app(
            applicant_id="APP-1002",
            age=41,
            income=78_000,
            employment_type="Self-employed",
            credit_score=690,
            loan_amount=130_000,
            tenure_months=60,
            existing_liabilities=8_000,
            location="Pune",
        )
    )
    assert state["decision"].classification == "Requires Manual Review"
    # The interesting assertion: all four agents must have contributed.
    for key in ("profile", "risk", "decision", "action"):
        assert key in state, f"missing {key} in state"


@pytest.mark.asyncio
async def test_anomaly_applicant_loan_to_income():
    state = await run_loan_workflow(
        _app(
            applicant_id="APP-1005",
            age=52,
            income=60_000,
            employment_type="Self-employed",
            credit_score=735,
            loan_amount=1_500_000,  # 25× income — exceeds 15× policy max
            tenure_months=84,
            existing_liabilities=10_000,
            location="Chennai",
        )
    )
    assert any("loan-to-income" in a for a in state["risk"].anomalies)
    assert state["decision"].classification == "Rejected"


@pytest.mark.asyncio
async def test_unknown_applicant_short_circuits():
    state = await run_loan_workflow(_app(applicant_id="APP-9999"))
    assert state["profile"].applicant_found is False
    assert state["decision"].classification == "Rejected"
    assert "risk" not in state  # short-circuit skipped the risk agent
    assert state["action"].case_id.startswith("CASE-")
