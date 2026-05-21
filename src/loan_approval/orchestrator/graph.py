"""LangGraph orchestrator wiring the four agents into a state machine.

Flow:
    START → profile → risk → decision → action → END

A conditional edge after `profile` short-circuits to `action` with a synthetic
'Rejected' decision if the applicant record was not found, which models a hard
fail in the upstream data layer.
"""
from __future__ import annotations

from datetime import datetime
from typing import Literal

from langgraph.graph import END, START, StateGraph

from loan_approval.agents import (
    applicant_profile,
    compliance_action,
    financial_risk,
    loan_decision,
)
from loan_approval.schemas import DecisionResult, LoanApplication, LoanState


async def _profile_node(state: LoanState) -> LoanState:
    profile = await applicant_profile.run(state["application"])
    return {"profile": profile}


async def _risk_node(state: LoanState) -> LoanState:
    risk = await financial_risk.run(state["application"], state["profile"])
    return {"risk": risk}


async def _decision_node(state: LoanState) -> LoanState:
    decision = await loan_decision.run(
        state["application"], state["profile"], state["risk"]
    )
    return {"decision": decision}


async def _action_node(state: LoanState) -> LoanState:
    decision = state.get("decision")
    if decision is None:
        # Short-circuit path: synthesize a Reject so the action layer still records a case.
        decision = DecisionResult(
            classification="Rejected",
            risk_score=1.0,
            confidence=0.95,
            key_factors=["applicant record missing", "cannot evaluate without identity match"],
            explanation=(
                "Applicant ID did not resolve in the master DB. Rejected as a hard fail "
                "before risk analysis was attempted."
            ),
            source="rules",
        )
    action = await compliance_action.run(state["application"], decision)
    return {"decision": decision, "action": action}


def _route_after_profile(state: LoanState) -> Literal["risk", "action"]:
    profile = state.get("profile")
    if profile and not profile.applicant_found:
        return "action"
    return "risk"


def build_graph():
    g: StateGraph = StateGraph(LoanState)
    g.add_node("profile", _profile_node)
    g.add_node("risk", _risk_node)
    g.add_node("decision", _decision_node)
    g.add_node("action", _action_node)

    g.add_edge(START, "profile")
    g.add_conditional_edges("profile", _route_after_profile, {"risk": "risk", "action": "action"})
    g.add_edge("risk", "decision")
    g.add_edge("decision", "action")
    g.add_edge("action", END)
    return g.compile()


_GRAPH = None


def get_graph():
    global _GRAPH
    if _GRAPH is None:
        _GRAPH = build_graph()
    return _GRAPH


async def run_loan_workflow(application: LoanApplication) -> LoanState:
    graph = get_graph()
    final_state: LoanState = await graph.ainvoke({"application": application})
    return final_state
