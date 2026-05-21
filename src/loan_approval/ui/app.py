"""Streamlit chatbot UI for the Loan Approval system.

The user fills the application form in the sidebar (or picks a seeded sample),
the UI submits to the FastAPI gateway, and the assistant message that comes
back contains the full decision with classification, risk, confidence,
key factors, and the case ID.
"""
from __future__ import annotations

import os
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

import httpx
import streamlit as st

# Allow `streamlit run` to find the package when invoked from repo root.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from loan_approval.config import GATEWAY_URL  # noqa: E402


st.set_page_config(page_title="Loan Approval Copilot", page_icon="💸", layout="wide")


SAMPLES: dict[str, dict[str, Any]] = {
    "Strong (APP-1001)": {
        "applicant_id": "APP-1001",
        "age": 34,
        "income": 180_000,
        "employment_type": "Salaried",
        "credit_score": 790,
        "loan_amount": 100_000,
        "tenure_months": 36,
        "existing_liabilities": 20_000,
        "location": "Bangalore",
    },
    "Borderline (APP-1002)": {
        "applicant_id": "APP-1002",
        "age": 41,
        "income": 78_000,
        "employment_type": "Self-employed",
        "credit_score": 690,
        "loan_amount": 130_000,
        "tenure_months": 60,
        "existing_liabilities": 8_000,
        "location": "Pune",
    },
    "Weak (APP-1003)": {
        "applicant_id": "APP-1003",
        "age": 28,
        "income": 32_000,
        "employment_type": "Contract",
        "credit_score": 540,
        "loan_amount": 80_000,
        "tenure_months": 36,
        "existing_liabilities": 8_000,
        "location": "Hyderabad",
    },
    "Incomplete profile (APP-1004)": {
        "applicant_id": "APP-1004",
        "age": 37,
        "income": 95_000,
        "employment_type": "Salaried",
        "credit_score": 720,
        "loan_amount": 60_000,
        "tenure_months": 36,
        "existing_liabilities": 6_000,
        "location": "Mumbai",
    },
    "Anomaly (APP-1005)": {
        "applicant_id": "APP-1005",
        "age": 52,
        "income": 60_000,
        "employment_type": "Self-employed",
        "credit_score": 735,
        "loan_amount": 1_500_000,
        "tenure_months": 84,
        "existing_liabilities": 10_000,
        "location": "Chennai",
    },
}


CLASSIFICATION_COLOR = {
    "Approved": "#1d9c4f",
    "Rejected": "#c0392b",
    "Requires Manual Review": "#d68910",
}


def _post_application(payload: dict[str, Any]) -> dict[str, Any]:
    payload = {**payload, "application_timestamp": datetime.utcnow().isoformat()}
    try:
        resp = httpx.post(f"{GATEWAY_URL}/applications", json=payload, timeout=60.0)
        resp.raise_for_status()
        return resp.json()
    except httpx.HTTPError as exc:
        return {"error": str(exc)}


def _render_decision(result: dict[str, Any]) -> None:
    if "error" in result:
        st.error(f"Gateway error: {result['error']}")
        return

    decision = result["decision"]
    profile = result["profile"]
    risk = result["risk"]
    action = result["action"]
    mode = result.get("llm_mode", "rules")

    color = CLASSIFICATION_COLOR.get(decision["classification"], "#555")
    st.markdown(
        f"<div style='display:inline-block;padding:6px 14px;border-radius:14px;"
        f"background:{color};color:white;font-weight:600;'>"
        f"{decision['classification']}</div>"
        f"&nbsp;&nbsp;<span style='color:#666;'>decision source: {mode}</span>",
        unsafe_allow_html=True,
    )

    c1, c2, c3 = st.columns(3)
    c1.metric("Risk score", f"{decision['risk_score']:.2f}")
    c2.metric("Confidence", f"{decision['confidence']:.2f}")
    c3.metric("Case ID", action["case_id"])

    st.markdown("**Explanation**")
    st.write(decision["explanation"])

    st.markdown("**Key factors**")
    for f in decision["key_factors"]:
        st.markdown(f"- {f}")

    with st.expander("Applicant profile assessment"):
        st.json(profile)
    with st.expander("Financial risk analysis"):
        st.json(risk)
    with st.expander("Compliance & action"):
        st.json(action)


def main() -> None:
    st.title("💸 Loan Approval Copilot")
    st.caption(
        "Multi-agent Agentic AI demo — Streamlit · FastAPI · LangGraph · FastMCP · Claude Sonnet 4.6"
    )

    if "history" not in st.session_state:
        st.session_state.history = []
        st.session_state.history.append(
            {
                "role": "assistant",
                "kind": "text",
                "text": (
                    "Hi — submit an application from the sidebar (or click a seeded sample) "
                    "and I'll run it through the loan-approval agent pipeline."
                ),
            }
        )

    with st.sidebar:
        st.header("Loan application")
        sample_choice = st.selectbox("Try a seeded applicant", ["(custom)"] + list(SAMPLES.keys()))
        if sample_choice != "(custom)":
            seed = SAMPLES[sample_choice]
        else:
            seed = SAMPLES["Strong (APP-1001)"]

        applicant_id = st.text_input("Applicant ID", value=seed["applicant_id"])
        age = st.number_input("Age", 18, 100, int(seed["age"]))
        income = st.number_input("Annual income", min_value=0.0, value=float(seed["income"]), step=1000.0)
        employment_type = st.selectbox(
            "Employment type",
            ["Salaried", "Self-employed", "Contract", "Unemployed"],
            index=["Salaried", "Self-employed", "Contract", "Unemployed"].index(
                seed["employment_type"]
            ),
        )
        credit_score = st.number_input("Credit score", 300, 900, int(seed["credit_score"]))
        loan_amount = st.number_input(
            "Loan amount", min_value=1000.0, value=float(seed["loan_amount"]), step=1000.0
        )
        tenure_months = st.number_input("Tenure (months)", 1, 480, int(seed["tenure_months"]))
        existing_liabilities = st.number_input(
            "Existing liabilities (annual)", min_value=0.0, value=float(seed["existing_liabilities"]), step=500.0
        )
        location = st.text_input("Location", value=seed.get("location", ""))

        submitted = st.button("Submit application", type="primary")

    for msg in st.session_state.history:
        with st.chat_message(msg["role"]):
            if msg.get("kind") == "decision":
                _render_decision(msg["result"])
            else:
                st.write(msg["text"])

    if submitted:
        payload = {
            "applicant_id": applicant_id,
            "age": age,
            "income": income,
            "employment_type": employment_type,
            "credit_score": credit_score,
            "loan_amount": loan_amount,
            "tenure_months": tenure_months,
            "existing_liabilities": existing_liabilities,
            "location": location,
        }
        user_text = (
            f"Submitting application for **{applicant_id}**: "
            f"₹{loan_amount:,.0f} over {tenure_months} months, "
            f"credit score {credit_score}, income ₹{income:,.0f}."
        )
        st.session_state.history.append({"role": "user", "kind": "text", "text": user_text})

        with st.chat_message("user"):
            st.write(user_text)

        with st.chat_message("assistant"):
            with st.spinner("Running multi-agent workflow…"):
                result = _post_application(payload)
            _render_decision(result)

        st.session_state.history.append({"role": "assistant", "kind": "decision", "result": result})


main()
