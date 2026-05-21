# Multi-Agent Agentic AI — Loan Approval System

End-to-end demo of an Agentic AI loan-approval system. A Streamlit chatbot
collects an application, a FastAPI gateway forwards it to a LangGraph
orchestrator, four domain agents each talk to a dedicated FastMCP server, and
Claude Sonnet 4.6 (with a deterministic rule-engine fallback) synthesizes the
final decision.

## Architecture

```
┌──────────────────┐        ┌─────────────────┐
│  Streamlit UI    │───────▶│  FastAPI        │
│  (chatbot, 8501) │  POST  │  /applications  │
└──────────────────┘        │  (gateway, 8080)│
                            └────────┬────────┘
                                     │
                                     ▼
                       ┌─────────────────────────┐
                       │  LangGraph orchestrator │
                       │ profile → risk →        │
                       │ decision → action       │
                       └─────────────────────────┘
                       │      │       │       │
                       ▼      ▼       ▼       ▼
                ┌──────────┬──────────┬──────────┬──────────────┐
                │ Profile  │  Risk    │ Decision │  Compliance  │
                │  Agent   │  Agent   │  Agent   │  & Action    │
                └────┬─────┴────┬─────┴────┬─────┴──────┬───────┘
                     │          │          │            │
                  MCP│       MCP│       MCP│         MCP│
                     ▼          ▼          ▼            ▼
                ┌──────────┬──────────┬───────────┬──────────────┐
                │Applicant │ RiskRules│ Decision  │ Notification │
                │   DB     │    DB    │ Synthesis │   System     │
                │ (sqlite) │ (sqlite) │ (Claude)  │  (sqlite)    │
                └──────────┴──────────┴───────────┴──────────────┘
```

All four MCP servers are FastMCP server objects called in-process by their
agents via FastMCP's in-memory transport — no stdio or sockets — but the
protocol contract (tool name + JSON-Schema input) is preserved so the same
agents could later be pointed at out-of-process MCP servers with no code
changes.

## Components

| Layer | Module | Role |
| --- | --- | --- |
| UI | [src/loan_approval/ui/app.py](src/loan_approval/ui/app.py) | Streamlit chatbot, sample applicants, decision rendering |
| Gateway | [src/loan_approval/gateway/main.py](src/loan_approval/gateway/main.py) | FastAPI `/applications`, `/applications/{case_id}`, `/healthz` |
| Orchestrator | [src/loan_approval/orchestrator/graph.py](src/loan_approval/orchestrator/graph.py) | LangGraph `StateGraph` with conditional routing |
| Agents | [src/loan_approval/agents/](src/loan_approval/agents/) | Four agents — each owns one MCP server |
| MCP servers | [src/loan_approval/mcp_servers/](src/loan_approval/mcp_servers/) | FastMCP servers exposing typed tools |
| LLM | [src/loan_approval/llm.py](src/loan_approval/llm.py) | Anthropic forced-tool-use + rule-engine fallback |
| Schemas | [src/loan_approval/schemas.py](src/loan_approval/schemas.py) | Pydantic models shared everywhere |
| DB seed | [src/loan_approval/db/seed.py](src/loan_approval/db/seed.py) | Idempotent SQLite seeding |

## LLM mode

* If `ANTHROPIC_API_KEY` is set in `.env`, the **DecisionSynthesis** MCP server
  calls **Claude Sonnet 4.6** (`claude-sonnet-4-6`) with `tool_choice` forcing
  a single `record_decision` tool call whose `input_schema` matches the
  `DecisionResult` Pydantic model. The system prompt is marked
  `cache_control: ephemeral` so repeated decisions benefit from prompt caching.
* If the key is missing or the API call fails, a transparent rule engine in
  [src/loan_approval/llm.py](src/loan_approval/llm.py) produces an equivalent
  `DecisionResult`. The UI labels the source as `llm` or `rules` so it's clear
  during a demo.

## Quickstart

```bash
pip install -r requirements.txt
cp .env.example .env             # optional — fill in ANTHROPIC_API_KEY if you have one
python run_all.py                # seeds DBs, starts FastAPI + Streamlit
```

Then open <http://localhost:8501>, pick a seeded applicant from the sidebar,
and submit. The assistant message will show the classification, risk score,
confidence, key factors, explanation, and case ID.

### Programmatic use

```bash
curl -s http://localhost:8080/applications \
  -H 'content-type: application/json' \
  -d '{
        "applicant_id":"APP-1001","age":34,"income":180000,
        "employment_type":"Salaried","credit_score":790,
        "loan_amount":400000,"tenure_months":60,
        "existing_liabilities":20000,"location":"Bangalore"
      }' | jq
```

### Tests

```bash
pytest
```

The test suite seeds the DBs, then drives the orchestrator directly (no HTTP)
across the five seeded scenarios — Strong, Borderline, Weak, Incomplete, and
Anomaly — and asserts both the classification and that every agent in the
chain contributed.

## Seeded applicants

| ID | Profile |
| --- | --- |
| `APP-1001` | Strong — high income, 790 credit, complete profile → **Approved** |
| `APP-1002` | Borderline — mid income, 690 credit, late payments → **Review** |
| `APP-1003` | Weak — low income, 540 credit, defaults → **Rejected** |
| `APP-1004` | Incomplete — KYC/income docs missing → **Review** |
| `APP-1005` | Anomaly — loan request 25× annual income → **Rejected** |

## Environment

| Var | Purpose | Default |
| --- | --- | --- |
| `ANTHROPIC_API_KEY` | Enables Claude Sonnet 4.6 for decision synthesis | unset (rule fallback) |
| `ANTHROPIC_MODEL` | Override model id | `claude-sonnet-4-6` |
| `GATEWAY_PORT` | FastAPI port | `8080` |
| `STREAMLIT_PORT` | Streamlit port | `8501` |
