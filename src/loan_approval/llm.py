"""LLM-driven decision synthesis with a deterministic rule-engine fallback.

When ANTHROPIC_API_KEY is set, we call Claude Sonnet 4.6 with a forced-tool-use
contract so the model is obligated to emit a strictly-typed JSON DecisionResult.
The long system prompt is marked with cache_control to demonstrate prompt
caching across repeated decisions.

When the key is absent, a transparent rule engine produces an equivalent
DecisionResult with classification, risk score, confidence and an explanation
assembled from the rule trace. The rest of the system is agnostic to which
path produced the result.
"""
from __future__ import annotations

import json
import logging
from typing import Any

from loan_approval.config import ANTHROPIC_API_KEY, ANTHROPIC_MODEL, llm_enabled
from loan_approval.schemas import (
    DecisionResult,
    LoanApplication,
    ProfileResult,
    RiskResult,
)

log = logging.getLogger(__name__)


DECISION_TOOL = {
    "name": "record_decision",
    "description": (
        "Record the final loan decision. You MUST call this tool exactly once "
        "with a well-formed JSON object that conforms to the schema."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "classification": {
                "type": "string",
                "enum": ["Approved", "Rejected", "Requires Manual Review"],
            },
            "risk_score": {"type": "number", "minimum": 0, "maximum": 1},
            "confidence": {"type": "number", "minimum": 0, "maximum": 1},
            "key_factors": {
                "type": "array",
                "items": {"type": "string"},
                "minItems": 1,
                "maxItems": 8,
            },
            "explanation": {"type": "string"},
        },
        "required": [
            "classification",
            "risk_score",
            "confidence",
            "key_factors",
            "explanation",
        ],
    },
}


SYSTEM_PROMPT = """You are the Loan Decision Synthesizer for a regulated bank.

Inputs you receive on each turn:
  • Applicant profile (income stability, employment risk, credit history)
  • Financial risk assessment (debt-to-income ratio, credit-score risk level,
    loan-amount risk, anomaly flags, reasoning)
  • The raw loan application

Your job is to produce a single, auditable decision using the `record_decision` tool.
You must call that tool exactly once. Do not produce free-text output outside the tool call.

Classification policy:
  • "Approved"  — credit profile is strong, DTI is comfortable, no anomalies,
                  applicant data complete.
  • "Rejected"  — credit profile is weak, OR DTI exceeds the high threshold,
                  OR critical anomalies (e.g. loan-to-income ratio absurd, missing
                  documentation that legally blocks approval).
  • "Requires Manual Review" — mixed signals: borderline credit, marginal DTI,
                  partial documentation, or contradictions between profile and risk.

Risk score: 0.0 = safest possible, 1.0 = most risky.
Confidence: how sure you are about the classification given the evidence.
Key factors: 3–6 short bullet-style strings naming the drivers of the decision.
Explanation: 2–4 sentences justifying the decision in plain language a loan officer can audit.

Be honest about uncertainty. If the profile is missing or the risk reasoning is thin,
prefer "Requires Manual Review" with a lower confidence over a confident wrong call.
"""


def _build_user_message(
    application: LoanApplication, profile: ProfileResult, risk: RiskResult
) -> str:
    return (
        "Loan application under evaluation:\n"
        f"{application.model_dump_json(indent=2)}\n\n"
        "Applicant profile assessment:\n"
        f"{profile.model_dump_json(indent=2)}\n\n"
        "Financial risk analysis:\n"
        f"{risk.model_dump_json(indent=2)}\n\n"
        "Call `record_decision` now."
    )


def _llm_decision(
    application: LoanApplication, profile: ProfileResult, risk: RiskResult
) -> DecisionResult:
    from anthropic import Anthropic

    client = Anthropic(api_key=ANTHROPIC_API_KEY)
    response = client.messages.create(
        model=ANTHROPIC_MODEL,
        max_tokens=1024,
        system=[
            {
                "type": "text",
                "text": SYSTEM_PROMPT,
                "cache_control": {"type": "ephemeral"},
            }
        ],
        tools=[DECISION_TOOL],
        tool_choice={"type": "tool", "name": "record_decision"},
        messages=[{"role": "user", "content": _build_user_message(application, profile, risk)}],
    )

    for block in response.content:
        if getattr(block, "type", None) == "tool_use" and block.name == "record_decision":
            args: dict[str, Any] = block.input  # type: ignore[assignment]
            return DecisionResult(source="llm", **args)

    raise RuntimeError("LLM did not produce a record_decision tool call")


# --------------------------------------------------------------------------- rules


def _rule_decision(
    application: LoanApplication, profile: ProfileResult, risk: RiskResult
) -> DecisionResult:
    factors: list[str] = []
    score_terms: list[float] = []

    cs = application.credit_score
    dti = risk.debt_to_income_ratio
    anomalies = risk.anomalies

    if cs >= 720:
        factors.append(f"Strong credit score ({cs})")
    elif cs < 580:
        factors.append(f"Weak credit score ({cs})")
    else:
        factors.append(f"Mid-tier credit score ({cs})")
    score_terms.append(max(0.0, min(1.0, (850 - cs) / 550)))

    if dti < 0.40:
        factors.append(f"Comfortable DTI ({dti:.2f})")
    elif dti > 0.60:
        factors.append(f"High DTI ({dti:.2f})")
    else:
        factors.append(f"Marginal DTI ({dti:.2f})")
    score_terms.append(max(0.0, min(1.0, dti)))

    if anomalies:
        factors.append("Anomalies: " + "; ".join(anomalies))
        score_terms.append(min(1.0, 0.3 * len(anomalies)))
    else:
        score_terms.append(0.0)

    if profile.completeness_flags:
        factors.append("Profile gaps: " + ", ".join(profile.completeness_flags))

    if profile.employment_risk == "High":
        factors.append(f"Employment risk: {profile.employment_risk}")
        score_terms.append(0.4)
    elif profile.employment_risk == "Medium":
        score_terms.append(0.2)
    else:
        score_terms.append(0.0)

    risk_score = sum(score_terms) / len(score_terms)
    risk_score = max(0.0, min(1.0, risk_score))

    critical_anomaly = any("loan-to-income" in a or "documentation" in a for a in anomalies)

    if cs >= 720 and dti < 0.40 and not anomalies and not profile.completeness_flags:
        classification = "Approved"
        confidence = 0.85 + min(0.1, (cs - 720) / 1000)
        explanation = (
            f"Applicant has a strong credit score of {cs}, comfortable debt-to-income "
            f"ratio of {dti:.2f}, no anomalies, and a complete profile. Approving."
        )
    elif cs < 580 or dti > 0.60 or critical_anomaly:
        classification = "Rejected"
        confidence = 0.80
        explanation = (
            f"Rejecting due to one or more disqualifying signals: credit score {cs}, "
            f"DTI {dti:.2f}, anomalies={anomalies or 'none'}."
        )
    else:
        classification = "Requires Manual Review"
        confidence = 0.6
        explanation = (
            f"Mixed signals — credit score {cs}, DTI {dti:.2f}, "
            f"employment risk {profile.employment_risk}. Routing to a human loan officer."
        )

    return DecisionResult(
        classification=classification,
        risk_score=round(risk_score, 3),
        confidence=round(confidence, 3),
        key_factors=factors[:6],
        explanation=explanation,
        source="rules",
    )


def synthesize_decision(
    application: LoanApplication, profile: ProfileResult, risk: RiskResult
) -> DecisionResult:
    if llm_enabled():
        try:
            return _llm_decision(application, profile, risk)
        except Exception as exc:  # pragma: no cover - network errors at demo time
            log.warning("LLM decision failed (%s); falling back to rule engine", exc)
    return _rule_decision(application, profile, risk)
