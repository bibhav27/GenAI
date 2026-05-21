"""Pydantic and TypedDict models shared across agents, orchestrator, and gateway."""
from __future__ import annotations

from datetime import datetime
from typing import Literal, Optional, TypedDict

from pydantic import BaseModel, Field, ConfigDict

Classification = Literal["Approved", "Rejected", "Requires Manual Review"]
RiskLevel = Literal["Low", "Medium", "High"]


class LoanApplication(BaseModel):
    model_config = ConfigDict(extra="forbid")

    applicant_id: str = Field(..., description="Unique applicant identifier")
    age: int = Field(..., ge=18, le=120)
    income: float = Field(..., ge=0, description="Gross annual income")
    employment_type: str = Field(..., description="Salaried / Self-employed / Contract / Unemployed")
    credit_score: int = Field(..., ge=300, le=900)
    loan_amount: float = Field(..., gt=0)
    tenure_months: int = Field(..., ge=1, le=480)
    existing_liabilities: float = Field(0.0, ge=0)
    location: str = Field("")
    application_timestamp: datetime = Field(default_factory=datetime.utcnow)


class ProfileResult(BaseModel):
    income_stability_score: float = Field(..., ge=0, le=1)
    employment_risk: RiskLevel
    credit_history_summary: str
    completeness_flags: list[str] = Field(default_factory=list)
    applicant_found: bool = True


class RiskResult(BaseModel):
    debt_to_income_ratio: float
    credit_score_risk_level: RiskLevel
    loan_amount_risk: RiskLevel
    anomalies: list[str] = Field(default_factory=list)
    reasoning: str


class DecisionResult(BaseModel):
    classification: Classification
    risk_score: float = Field(..., ge=0, le=1, description="0 = safe, 1 = risky")
    confidence: float = Field(..., ge=0, le=1)
    key_factors: list[str]
    explanation: str
    source: Literal["llm", "rules"] = "rules"


class ActionResult(BaseModel):
    action_taken: str
    notification_sent: bool
    case_id: str
    timestamp: datetime
    summary: str


class LoanState(TypedDict, total=False):
    application: LoanApplication
    profile: ProfileResult
    risk: RiskResult
    decision: DecisionResult
    action: ActionResult
    errors: list[str]
