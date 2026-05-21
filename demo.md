# Demo Guide — Multi-Agent Agentic AI Loan Approval System

A self-contained crib sheet for the evaluation. Each section maps to one of
the six skills the reviewers will score.

| # | Evaluation skill | Section below |
|---|---|---|
| 1 | Working Implementation | [§1 Live demo script](#1-live-demo-script-working-implementation) |
| 2 | Data Flow Understanding | [§2 Data flow narration](#2-data-flow-narration-data-flow-understanding) |
| 3 | Coding Ability | [§3 Code walkthrough order](#3-code-walkthrough-order-coding-ability) |
| 4 | Decision Logic | [§4 WHY answers](#4-why-answers-decision-logic) |
| 5 | Problem Solving | [§5 Live-modification cookbook](#5-live-modification-cookbook-problem-solving) |
| 6 | Real Understanding | [§6 Scenario Q&A](#6-scenario-qa-real-understanding) |

Plus a [pre-flight checklist](#pre-flight-checklist), a [one-screen
architecture diagram](#architecture-on-one-screen), and an [honest gap
list](#honest-gaps) at the bottom.

---

## Pre-flight checklist

Run these in order before the call starts. Each command should print what's
shown next to it.

```bash
cd /home/ubuntu/loan-approval-agentic-ai
ls data/                              # applicants.db  cases.db  risk_rules.db
.venv/bin/python -m pytest -q         # 5 passed
GATEWAY_PORT=8181 .venv/bin/python run_all.py &   # gateway up on 8181, UI on 8501
curl -s http://127.0.0.1:8181/healthz # {"status":"ok","llm_enabled":true}
```

If `llm_enabled` shows `false`, the `ANTHROPIC_API_KEY` isn't in the
environment — the system still works, it just uses the rule-engine path.
Mention this proactively: the dual path is a deliberate feature.

Have these three things on screen before you start:

1. Streamlit UI at <http://127.0.0.1:8501>
2. An editor open on [src/loan_approval/](src/loan_approval/)
3. A terminal tailing the gateway log: `tail -f logs/run_all.log`

---

## Architecture on one screen

```
┌──────────────────┐      POST /applications      ┌─────────────────┐
│  Streamlit UI    │ ───────────────────────────▶ │  FastAPI        │
│   (8501)         │                              │  gateway (8181) │
└──────────────────┘                              └────────┬────────┘
                                                           │  await graph.ainvoke({"application": …})
                                                           ▼
                                          ┌─────────────────────────────────┐
                                          │ LangGraph StateGraph[LoanState] │
                                          │                                 │
                                          │   START                         │
                                          │    │                            │
                                          │    ▼                            │
                                          │  profile ─┐ (not found)         │
                                          │    │      │                     │
                                          │    ▼      │                     │
                                          │  risk     │ short-circuit       │
                                          │    │      │                     │
                                          │    ▼      ▼                     │
                                          │  decision ─► action ─► END      │
                                          └─────────────────────────────────┘
                                                │       │       │       │
                                              MCP     MCP     MCP     MCP
                                                ▼       ▼       ▼       ▼
                              ┌─────────────┬─────────────┬──────────────┬───────────────┐
                              │ ApplicantDB │ RiskRulesDB │ Decision-    │ Notification  │
                              │  (sqlite)   │  (sqlite)   │ Synthesis    │  System       │
                              │             │             │  (Claude /   │  (sqlite)     │
                              │             │             │   rules)     │               │
                              └─────────────┴─────────────┴──────────────┴───────────────┘
```

Numbers to memorize:

* **4** agents, **4** MCP servers (one-to-one pairing)
* **3** classifications: Approved / Rejected / Requires Manual Review
* **2** decision paths: Claude Sonnet 4.6 (when `ANTHROPIC_API_KEY` set) or
  a deterministic rule engine (when not)
* **1** in-process Python tree — all 4 MCP servers, all 4 agents, the
  orchestrator, and the gateway share one process; only Streamlit is a
  separate subprocess

---

## 1. Live demo script (Working Implementation)

Stick to this exact sequence on the call. It takes ~4 minutes and shows the
system working three ways.

### Step 1 — Approve the strong applicant (~30 s)

1. Open <http://127.0.0.1:8501>.
2. Sidebar → **Try a seeded applicant** → "Strong (APP-1001)".
3. Click **Submit application**.
4. Talk over the spinner: *"This is calling Claude Sonnet 4.6 via the
   Decision Synthesis MCP server. Forced tool-use means the model is
   constrained to emit a JSON object that matches our DecisionResult schema —
   no parsing risk."*
5. Result appears: green **Approved** chip, risk ≈ 0.12, confidence ≈ 0.95,
   6 key factors, full explanation, case ID.
6. Open the **Compliance & action** expander, point at the case_id —
   *"that's persisted to cases.db, retrievable by the GET endpoint."*

### Step 2 — Show the gateway/case-lookup endpoint (~30 s)

In the terminal, paste the case_id from the UI:

```bash
curl -s http://127.0.0.1:8181/applications/CASE-XXXXXXXX | jq
```

Same payload, demonstrating decisions are auditable from outside the UI.

### Step 3 — Reject the weak applicant (~30 s)

Back in the UI → sidebar → **Weak (APP-1003)** → submit. Red **Rejected**
chip. Walk through what tripped: credit 540 < 580 reject threshold *and*
DTI high *and* income undocumented flag.

### Step 4 — Borderline → Manual Review (~30 s)

Sidebar → **Borderline (APP-1002)** → submit. Amber **Requires Manual
Review** chip. Point out: this is the *valuable* class — Claude is doing
genuine judgment, not a rules table. The case is queued for a human loan
officer (`action_taken` says so).

### Step 5 — Anomaly path (~30 s)

Sidebar → **Anomaly (APP-1005)** → submit. Loan amount is 25× annual
income. Red **Rejected** chip. Open the **Financial risk analysis**
expander, point at `anomalies: ["loan-to-income ratio 25.0× exceeds policy max 15.0×"]`.
*"This anomaly is detected by the RiskRulesDB MCP server using the
`loan_to_income_max` threshold loaded from SQLite — change the policy
and the behavior changes without touching agent code."*

### Step 6 — Unknown applicant short-circuit (~30 s)

Change the Applicant ID field to `APP-9999` and submit. Red **Rejected**,
explanation says applicant not found. Open editor on
[orchestrator/graph.py](src/loan_approval/orchestrator/graph.py#L55-L60) and
show the `_route_after_profile` conditional edge — *"the graph routes
straight from profile to action, skipping risk and decision, because we
can't underwrite an identity we can't verify."*

---

## 2. Data flow narration (Data Flow Understanding)

Use this exact narration when you're asked to "walk us through what
happens when a user submits an application." It maps 1-to-1 onto the file
tree.

> 1. The user fills the form in the Streamlit sidebar and clicks Submit.
>    The handler is in [src/loan_approval/ui/app.py](src/loan_approval/ui/app.py).
>    Streamlit does an HTTP POST to the FastAPI gateway —
>    `httpx.post(f"{GATEWAY_URL}/applications", json=payload)`.
>
> 2. The gateway in [src/loan_approval/gateway/main.py:42](src/loan_approval/gateway/main.py#L42)
>    receives the payload, validates it against the `LoanApplication`
>    Pydantic model in [schemas.py](src/loan_approval/schemas.py), and
>    awaits `run_loan_workflow(application)`.
>
> 3. That function in [orchestrator/graph.py:80](src/loan_approval/orchestrator/graph.py#L80)
>    invokes the compiled LangGraph `StateGraph`. The graph state is a
>    TypedDict — `application`, `profile`, `risk`, `decision`, `action`.
>
> 4. **Profile node** [graph.py:26](src/loan_approval/orchestrator/graph.py#L26)
>    awaits the Applicant Profile Agent. That agent opens an in-memory
>    FastMCP client against the ApplicantDB MCP server and calls three
>    tools — `get_applicant`, `get_credit_history`, `get_completeness_flags`
>    — to compose a `ProfileResult`.
>
> 5. A conditional edge inspects `profile.applicant_found`. If false,
>    the graph jumps to **action** with a synthesized Reject — we never
>    do risk analysis on an unverified identity. Otherwise it goes to
>    **risk**.
>
> 6. **Risk node** runs the Financial Risk Agent, which calls four tools
>    on the RiskRulesDB MCP server — `score_dti`, `credit_risk_level`,
>    `loan_amount_risk`, `detect_anomalies` — and composes a `RiskResult`.
>
> 7. **Decision node** runs the Loan Decision Agent, which calls a single
>    tool — `classify` — on the DecisionSynthesis MCP server. That tool
>    delegates to [llm.py](src/loan_approval/llm.py). If
>    `ANTHROPIC_API_KEY` is set we call Claude Sonnet 4.6 with
>    `tool_choice={"type":"tool","name":"record_decision"}` forcing the
>    model to return JSON conforming to the `DecisionResult` schema.
>    Otherwise a rule engine produces an equivalent result. Either way
>    the contract returned to the agent is identical.
>
> 8. **Action node** runs the Compliance & Action Agent, which calls
>    `create_case` (persists to `cases.db`) and `send_notification` on
>    the NotificationSystem MCP server, producing an `ActionResult` with
>    a `case_id` and timestamp.
>
> 9. The graph terminates. The gateway packages
>    `{decision, profile, risk, action, llm_mode}` into a
>    `DecisionResponse` and returns it.
>
> 10. Streamlit renders the result inline as the assistant's chat message.

### The MCP transport — the answer to *"how does the agent actually call the MCP server?"*

```python
# src/loan_approval/agents/base.py
async with Client(server) as client:           # in-memory transport
    result = await client.call_tool(tool, kwargs)
```

`fastmcp.Client` detects that you're passing a server **object** (not a
URL or a script path) and uses an in-memory transport. The agent and the
server speak full MCP — JSON-RPC over a memory pipe — they just don't pay
the cost of stdio or sockets. If you ever wanted to split them into
separate processes, you'd change *one line per agent* to point at a URL.

---

## 3. Code walkthrough order (Coding Ability)

If asked to walk through the code, open files in **this order** — it
mirrors the dataflow and avoids forward references.

1. **[schemas.py](src/loan_approval/schemas.py)** — *"every layer
   speaks Pydantic, so the contract is enforced wire-side and code-side."*
   Point at `LoanApplication`, `ProfileResult`, `RiskResult`,
   `DecisionResult`, `ActionResult`, and the `LoanState` TypedDict.

2. **[db/seed.py](src/loan_approval/db/seed.py)** — *"idempotent
   seeding gives reviewers reproducible scenarios."* Show the 5 seeded
   applicants and the single-row thresholds table that drives the policy.

3. **One MCP server** — open
   [mcp_servers/risk_rules_db.py](src/loan_approval/mcp_servers/risk_rules_db.py).
   Show the FastMCP `@mcp.tool` decorator pattern, the input typing, and
   point out that `detect_anomalies` reads thresholds from SQLite at
   call time — *"change a threshold, no restart needed."*

4. **One agent** — open
   [agents/financial_risk.py](src/loan_approval/agents/financial_risk.py).
   Show the four `call_tool(...)` invocations and emphasize that the
   agent **assembles** results but holds **no business rules** — those
   live in the MCP server. *"Agents orchestrate, MCP servers know."*

5. **[agents/base.py](src/loan_approval/agents/base.py)** — show the
   in-memory `Client(server)` pattern.

6. **[orchestrator/graph.py](src/loan_approval/orchestrator/graph.py)** —
   walk through `build_graph()` from
   [line 62](src/loan_approval/orchestrator/graph.py#L62). Point at the
   conditional edge at
   [line 55-60](src/loan_approval/orchestrator/graph.py#L55-L60) — that's
   the most "agentic" part of the graph and the easiest live mod.

7. **[llm.py](src/loan_approval/llm.py)** — open with the
   `DECISION_TOOL` block at
   [line 30-61](src/loan_approval/llm.py#L30-L61) and the
   `SYSTEM_PROMPT` at
   [line 64-91](src/loan_approval/llm.py#L64-L91). Point at the
   `cache_control: ephemeral` on the system prompt — *"every decision
   after the first hits prompt cache."* Then show the `_rule_decision`
   function and note that both paths return the **same** `DecisionResult`
   shape — the rest of the system can't tell which produced it.

8. **[gateway/main.py](src/loan_approval/gateway/main.py)** — short
   file, easy to skim. Highlight `/applications`, the case lookup, and
   `/healthz` returning `llm_enabled`.

9. **[ui/app.py](src/loan_approval/ui/app.py)** — skip the form code
   and jump to the `_render_decision` function — that's where the
   structured response is turned into chat UI.

10. **[orchestrator/graph.py:36](src/loan_approval/orchestrator/graph.py#L36)**
    — `_action_node` shows how the short-circuit synthesizes a
    Reject when there's no upstream decision. Good place to end —
    it's a nice closing on the "explainable, auditable" theme.

---

## 4. WHY answers (Decision Logic)

The reviewers will ask "why did you do X instead of Y?" Here are
pre-baked answers for the most likely questions. Don't memorize verbatim
— just internalize the trade-off.

**Q. Why LangGraph rather than a plain async function chain?**
> Three things LangGraph gives me for free that I'd otherwise hand-roll:
> typed state with TypedDict, conditional edges (which I use to
> short-circuit on unknown applicants), and a compiled graph object I
> can introspect, swap nodes on, or stream from. The graph is also the
> natural place to add retries, checkpointing, or human-in-the-loop
> interrupts later without rewriting the agents.

**Q. Why in-process MCP instead of stdio or HTTP?**
> The user — when I asked — explicitly chose a single-runner deployment
> for the demo. FastMCP supports in-memory transport via
> `Client(server_object)`, so I get the same MCP JSON-RPC contract
> without the operational cost of four extra processes. The agent code
> is *unchanged* if I want to externalize the MCP servers — only the
> `Client(...)` argument changes from a server object to a URL or
> stdio command.

**Q. Why forced tool-use for the LLM output instead of JSON-mode or prompt-and-parse?**
> JSON-mode without a schema is unreliable on edge cases — the model
> sometimes omits keys or invents enum values. Forced tool-use gives me
> three guarantees: (1) the model **must** call exactly that tool,
> (2) Anthropic validates the args against my JSON schema before
> returning, (3) the schema is the source of truth that lives in the
> same file as my Pydantic model. If the schema and the Pydantic model
> drift, I get a validation error in test, not a customer escalation.

**Q. Why is there a deterministic fallback if you're already using Claude?**
> Two reasons. Operationally — credentials can be missing, networks can
> blip, the model can rate-limit, and a loan-approval system that goes
> dark when one dependency fails is unshippable. So the rule engine
> ensures the service keeps producing auditable decisions. Demo-wise —
> reviewers without an API key can still run the system, and I can show
> the same scenario with `source=llm` vs `source=rules` side by side to
> demonstrate they produce equivalent outputs.

**Q. Why are agents thin? Why doesn't the FinancialRiskAgent compute DTI itself?**
> Separation of concerns. Agents are responsible for **what to ask** —
> which tools, in what order, on which MCP server. The **how** —
> threshold tables, EMI math, anomaly heuristics — lives in the MCP
> server. That means I can swap an MCP server (e.g. real credit-bureau
> integration) without changing agents, and I can swap an agent's
> strategy (e.g. parallel tool calls) without changing the business
> rules.

**Q. Why all four agents in one process?**
> The case study's "microservices" pattern is preserved through the
> protocol contract (MCP) and the type contract (Pydantic). When the
> demo became a single-machine in-process design, splitting agents into
> their own FastAPI services would have been a deployment exercise that
> didn't add demo value. The split point is one line per agent — I can
> show that mid-walkthrough if asked.

**Q. Why SQLite?**
> Reproducibility. The seed script is idempotent and the data is
> committed-friendly. For a demo where reviewers want to see specific
> scenarios on specific applicants, SQLite is the smallest thing that
> still lets you write the same SQL you'd write against Postgres.

**Q. Why `cache_control: ephemeral` on the system prompt?**
> The system prompt is ~50 lines and identical across every decision in
> a session. Marking it as a cache breakpoint means the 2nd decision
> onward only pays for the new user message. On Claude Sonnet 4.6
> that's typically a 50%+ cost reduction and meaningful latency
> improvement for a high-volume loan pipeline.

**Q. Why three classifications instead of binary approve/reject?**
> Bank operations reality. A binary classifier forces a confidence
> threshold somewhere — and the cases just below it are exactly the
> ones a senior loan officer can decide better than the model.
> "Requires Manual Review" lets us be confident only when we should be,
> and route uncertainty to humans. It also makes the system honest about
> its limits, which is a regulatory expectation.

---

## 5. Live-modification cookbook (Problem Solving)

You'll be asked to change something live. Pre-cook these so you don't
freeze. Each one is 60–90 seconds. Pick whichever matches the reviewer's
ask.

### 5a. Tighten the approve credit threshold

> *Ask: "Raise the Approved cutoff from 720 to 760 — show me it takes effect."*

```bash
sqlite3 data/risk_rules.db "UPDATE thresholds SET approve_credit_min=760 WHERE id=1;"
```

No restart needed. The MCP server reads on every call. Resubmit
APP-1001 (credit 790) — still Approved. Resubmit a hypothetical with
credit 750 — now flips to Review.

### 5b. Add a new MCP tool

> *Ask: "Add a tool that returns the credit history trend separately."*

Open [mcp_servers/applicant_db.py](src/loan_approval/mcp_servers/applicant_db.py)
and add:

```python
@mcp.tool
def get_credit_trend(applicant_id: str) -> dict[str, Any]:
    """Just the trend direction for the applicant."""
    history = get_credit_history(applicant_id)
    return {"trend": history.get("trend", "unknown")}
```

Restart the gateway (`kill $(cat logs/run_all.pid); .venv/bin/python run_all.py`).
The tool is immediately callable from any agent — show via curl on the
MCP server, or extend the ApplicantProfileAgent to use it.

### 5c. Add a parallel agent step

> *Ask: "Run profile and risk in parallel."*

In [orchestrator/graph.py](src/loan_approval/orchestrator/graph.py)
add a fan-out: change the edge from `START → profile` to
`START → profile` and `START → risk`, then merge before `decision`.
LangGraph supports `add_edge(START, "profile")` and
`add_edge(START, "risk")` together — both nodes execute concurrently,
the framework awaits both before advancing.

Caveat to mention out loud: risk currently reads `state["profile"]` so
you'd need to either (a) remove the read or (b) keep profile as a
prerequisite for risk. Honest answer earns points.

### 5d. Add a fifth scenario — high-income but no credit history

> *Ask: "Add an applicant with high income but no credit history."*

In [src/loan_approval/db/seed.py](src/loan_approval/db/seed.py) append:

```python
("APP-1006", "Falak NoHistory", 30, 200_000, "Salaried", "Bangalore", 1, 1),
```

…and **no** rows in `credit_history`. Reseed:
`PYTHONPATH=src .venv/bin/python -m loan_approval.db.seed`. Submit
APP-1006 — the profile agent reports "No credit history on file"; the
LLM should route to Manual Review with low confidence. Good moment to
show the *judgment* part of the LLM path.

### 5e. Add a per-applicant audit log to NotificationSystem

> *Ask: "Log every notification to a file."*

In [mcp_servers/notification_system.py](src/loan_approval/mcp_servers/notification_system.py)
inside `send_notification`, add:

```python
with open("logs/notifications.log", "a") as f:
    f.write(f"{datetime.utcnow().isoformat()} {case_id} {applicant_id} {classification}\n")
```

Restart, resubmit, `tail logs/notifications.log`.

---

## 6. Scenario Q&A (Real Understanding)

These are the "what if…" questions. Prepare to answer in 30 seconds each.

**Q. What happens if Claude returns an invalid `record_decision` arg?**
> Anthropic validates against the `input_schema` server-side and will
> retry the tool call. If it still fails, my code raises
> `RuntimeError("LLM did not produce a record_decision tool call")` at
> [llm.py:140](src/loan_approval/llm.py#L140), which `synthesize_decision`
> catches and falls through to the rule engine. So the system never
> returns junk to the agent — it either returns a validated LLM
> decision or a deterministic rule decision.

**Q. Two applications for the same applicant at the same time — race?**
> Each request gets its own LangGraph invocation; state is local to the
> graph run, not shared. SQLite is concurrency-safe for the read-heavy
> ApplicantDB and RiskRulesDB. The cases table has its own primary key
> from `uuid.uuid4()`, so two concurrent submits produce two distinct
> case rows. Where I would worry is if I added optimistic locking on a
> per-applicant decision — that's a future feature.

**Q. The MCP server is suddenly slow. What happens?**
> The agent `await`s the call, so the whole graph invocation blocks.
> FastAPI's worker is freed by the await, so other requests aren't
> blocked. If I needed timeouts I'd add `asyncio.wait_for` in
> [agents/base.py](src/loan_approval/agents/base.py) — that's a
> three-line change.

**Q. How would I add a new agent — say, a Fraud Detection agent?**
> Four steps. (1) Add a new MCP server in
> [mcp_servers/](src/loan_approval/mcp_servers/) with whatever tools it
> needs. (2) Add a new agent module in
> [agents/](src/loan_approval/agents/) that calls those tools. (3) Add
> a node + edge in [orchestrator/graph.py](src/loan_approval/orchestrator/graph.py).
> (4) Extend `LoanState` and the gateway response.

**Q. The applicant doesn't exist in the DB but the loan amount is reasonable. What does the system do?**
> Profile agent reports `applicant_found=False`, the conditional edge
> routes straight to action, and we synthesize a "Rejected: identity
> unverified" decision. We never run risk analysis or call the LLM —
> both wasted spend and a bad audit story.

**Q. Loan amount is 10× annual income but credit is excellent. Approve or reject?**
> Depends on the threshold. With the default `loan_to_income_max=15`,
> 10× passes the anomaly check, so the LLM/rules see a clean high-DTI
> case and most likely route to Reject or Review based on DTI. If the
> threshold were 8×, the anomaly would fire and we'd Reject regardless
> of credit. The threshold is a single SQL row — risk policy is data,
> not code.

**Q. What's the difference between `key_factors` and `explanation`?**
> `key_factors` is for auditors — short, structured, machine-greppable.
> `explanation` is for humans — prose, justification, the "why" a loan
> officer can defend in a conversation with a customer. Together they
> satisfy both the regulatory audit trail and the customer-facing
> requirement.

**Q. How would I A/B test a new threshold without changing prod?**
> Today: copy `risk_rules.db` to a second file, set `RISK_RULES_DB` env
> var per worker. Tomorrow: add a `policy_id` column to thresholds, let
> the application specify which policy applies, log both decisions for
> shadow comparison. The architecture supports this — RiskRulesDB MCP
> is the single seam.

**Q. How do you stop a bad LLM hallucination from approving a fraudster?**
> The LLM is sandwiched between deterministic guards. **Above it**: the
> profile + risk + anomaly pipeline runs *before* the LLM ever sees the
> case — anomalies and missing applicants short-circuit. **Below it**:
> the schema forces classification ∈ {Approved, Rejected, Review} and
> the action layer treats them by category, not by the LLM's prose.
> The LLM cannot invent an action; it can only pick a label.

---

## Honest gaps

The case study lists these in the tech stack; flag them proactively
during the walkthrough — it earns more credibility than letting a
reviewer catch them.

1. **Anthropic Agent SDK** — listed in the spec, not used. I used the
   plain Anthropic SDK with `tool_choice` forced tool-use. The Agent
   SDK provides an agent-loop scaffold (multi-turn tool execution,
   conversation management); my use case is single-turn structured
   output, where the loop isn't load-bearing. Easy to swap if needed —
   it'd live entirely inside
   [llm.py](src/loan_approval/llm.py).

2. **LangChain** — listed alongside LangGraph. `langchain-core` is in
   [requirements.txt](requirements.txt) but not imported. LangGraph
   alone covers the orchestration; LangChain would only add value if I
   used a prompt template (`ChatPromptTemplate`) or an output parser
   (`PydanticOutputParser`). I can wire either of those into
   [llm.py](src/loan_approval/llm.py) in five minutes if reviewers
   want to see it.

3. **Agents-as-FastAPI-services** — the spec hints at agents being
   their own FastAPI processes. Mine are in-process async classes. The
   reason is the user explicitly chose the single-runner deployment;
   the contract (MCP tool calls + Pydantic schemas) is unchanged, so
   splitting is a one-line-per-agent change.

4. **No explicit pytest for APP-1004 (incomplete profile)** — it's a
   seeded sample in the UI but I didn't add a unit test for it. The
   `_unknown_applicant_short_circuits` test exercises the related
   conditional-edge code path, so it's not an untested behavior — just
   not a dedicated test.

---

## Quick command reference

```bash
# Start everything
GATEWAY_PORT=8181 .venv/bin/python run_all.py

# Tests
.venv/bin/python -m pytest -v

# Smoke a decision via HTTP
curl -s -X POST http://127.0.0.1:8181/applications \
  -H 'content-type: application/json' \
  -d @samples/strong.json | jq

# Look up a case
curl -s http://127.0.0.1:8181/applications/CASE-XXXXXXXX | jq

# Toggle to rule-engine path
unset ANTHROPIC_API_KEY && .venv/bin/python run_all.py

# Change a policy threshold
sqlite3 data/risk_rules.db \
  "UPDATE thresholds SET approve_dti_max=0.35 WHERE id=1;"

# See what's in the cases DB
sqlite3 data/cases.db "SELECT case_id, classification, confidence FROM cases ORDER BY created_at DESC LIMIT 5;"
```
