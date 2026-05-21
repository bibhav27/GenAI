"""Central configuration: paths, ports, env loading."""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
DATA_DIR = PROJECT_ROOT / "data"
DATA_DIR.mkdir(exist_ok=True)

APPLICANTS_DB = DATA_DIR / "applicants.db"
RISK_RULES_DB = DATA_DIR / "risk_rules.db"
CASES_DB = DATA_DIR / "cases.db"

GATEWAY_HOST = os.environ.get("GATEWAY_HOST", "127.0.0.1")
GATEWAY_PORT = int(os.environ.get("GATEWAY_PORT", "8080"))
GATEWAY_URL = f"http://{GATEWAY_HOST}:{GATEWAY_PORT}"

STREAMLIT_PORT = int(os.environ.get("STREAMLIT_PORT", "8501"))

ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "").strip()
ANTHROPIC_MODEL = os.environ.get("ANTHROPIC_MODEL", "claude-sonnet-4-6").strip()


def llm_enabled() -> bool:
    return bool(ANTHROPIC_API_KEY)
