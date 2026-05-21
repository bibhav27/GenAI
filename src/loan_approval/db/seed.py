"""Idempotent seed script for the three SQLite databases backing the MCP servers."""
from __future__ import annotations

import sqlite3
from datetime import datetime
from pathlib import Path

from loan_approval.config import APPLICANTS_DB, CASES_DB, RISK_RULES_DB


def _connect(path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def seed_applicants() -> None:
    conn = _connect(APPLICANTS_DB)
    with conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS applicants (
                applicant_id TEXT PRIMARY KEY,
                full_name TEXT NOT NULL,
                age INTEGER NOT NULL,
                income REAL NOT NULL,
                employment_type TEXT NOT NULL,
                location TEXT,
                kyc_complete INTEGER NOT NULL DEFAULT 1,
                income_documented INTEGER NOT NULL DEFAULT 1
            );

            CREATE TABLE IF NOT EXISTS credit_history (
                applicant_id TEXT NOT NULL,
                year INTEGER NOT NULL,
                credit_score INTEGER NOT NULL,
                defaults INTEGER NOT NULL DEFAULT 0,
                late_payments INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY (applicant_id, year),
                FOREIGN KEY (applicant_id) REFERENCES applicants(applicant_id)
            );
            """
        )

        rows = [
            # applicant_id, name, age, income, employment, location, kyc, income_doc
            ("APP-1001", "Aanya Strong", 34, 180_000, "Salaried", "Bangalore", 1, 1),
            ("APP-1002", "Bharat Borderline", 41, 78_000, "Self-employed", "Pune", 1, 1),
            ("APP-1003", "Chetan Weak", 28, 32_000, "Contract", "Hyderabad", 1, 0),
            ("APP-1004", "Divya Incomplete", 37, 95_000, "Salaried", "Mumbai", 0, 0),
            ("APP-1005", "Eshan Anomaly", 52, 60_000, "Self-employed", "Chennai", 1, 1),
        ]
        conn.executemany(
            "INSERT OR REPLACE INTO applicants VALUES (?, ?, ?, ?, ?, ?, ?, ?)", rows
        )

        history = [
            # Strong: stable high scores
            ("APP-1001", 2023, 780, 0, 0),
            ("APP-1001", 2024, 790, 0, 0),
            ("APP-1001", 2025, 800, 0, 0),
            # Borderline: mid-range with one late payment
            ("APP-1002", 2023, 680, 0, 1),
            ("APP-1002", 2024, 690, 0, 2),
            ("APP-1002", 2025, 700, 0, 0),
            # Weak: declining, with a default
            ("APP-1003", 2023, 590, 0, 3),
            ("APP-1003", 2024, 560, 1, 4),
            ("APP-1003", 2025, 540, 1, 2),
            # Incomplete profile: only one year of history
            ("APP-1004", 2025, 720, 0, 0),
            # Anomaly: solid history but loan request will be the issue
            ("APP-1005", 2023, 730, 0, 0),
            ("APP-1005", 2024, 740, 0, 0),
            ("APP-1005", 2025, 735, 0, 0),
        ]
        conn.executemany(
            "INSERT OR REPLACE INTO credit_history VALUES (?, ?, ?, ?, ?)", history
        )
    conn.close()


def seed_risk_rules() -> None:
    conn = _connect(RISK_RULES_DB)
    with conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS thresholds (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                approve_credit_min INTEGER NOT NULL,
                reject_credit_max INTEGER NOT NULL,
                approve_dti_max REAL NOT NULL,
                reject_dti_min REAL NOT NULL,
                loan_to_income_max REAL NOT NULL
            );
            """
        )
        conn.execute(
            """
            INSERT OR REPLACE INTO thresholds
                (id, approve_credit_min, reject_credit_max, approve_dti_max, reject_dti_min, loan_to_income_max)
            VALUES (1, 720, 580, 0.40, 0.60, 15.0)
            """
        )
    conn.close()


def seed_cases() -> None:
    conn = _connect(CASES_DB)
    with conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS cases (
                case_id TEXT PRIMARY KEY,
                applicant_id TEXT NOT NULL,
                classification TEXT NOT NULL,
                risk_score REAL NOT NULL,
                confidence REAL NOT NULL,
                explanation TEXT,
                key_factors TEXT,
                created_at TEXT NOT NULL
            );
            """
        )
    conn.close()


def main() -> None:
    seed_applicants()
    seed_risk_rules()
    seed_cases()
    print(
        f"[seed] OK — applicants={APPLICANTS_DB} risk_rules={RISK_RULES_DB} cases={CASES_DB} "
        f"at {datetime.utcnow().isoformat()}Z"
    )


if __name__ == "__main__":
    main()
