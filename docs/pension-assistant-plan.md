# Hackathon plan: Pension management assistant

**Status: BUILT and verified (see section 14). This document is the plan it was built from; where reality differs, section 14 says so.** The use case, rules, mock data, scenarios and
interface contracts are specified in [pension-assistant-requirements.md](pension-assistant-requirements.md). This
document says **how and in what order** it will be built.

It replaces [hackathon-support-desk-plan.md](hackathon-support-desk-plan.md) as the primary plan (the refund desk stays
as a fallback). The architecture is the same pattern with a different domain.

All names, data and amounts are fictional ("Kestrel Pensions"). No real company, vendor or customer is named anywhere.

## Contents

1. [Goal and constraints](#1-goal-and-constraints)
2. [Architecture](#2-architecture)
3. [User interface design](#3-user-interface-design)
4. [Components](#4-components)
5. [What was verified about the APIs](#5-what-was-verified-about-the-apis)
6. [File layout](#6-file-layout)
7. [Build order](#7-build-order)
8. [The 5-minute demo script](#8-the-5-minute-demo-script)
9. [Test plan](#9-test-plan)
10. [Risks and mitigations](#10-risks-and-mitigations)
11. [Out of scope: cloud agent platform](#11-out-of-scope-cloud-agent-platform)
12. [Decisions and defaults](#12-decisions-and-defaults)
13. [Definition of done](#13-definition-of-done)
14. [Build status and how to run it](#14-build-status-and-how-to-run-it)

---

## 1. Goal and constraints

**Goal:** a five-minute demo showing one small application that combines every hackathon concept, in a form a judge can
follow.

The demo covers the five core agentic concepts, plus the **user interface**, **safety and governance**, and
**engineering** concepts that make an agentic application usable and trustworthy.

**Core agentic concepts**

| Concept | How the demo shows it |
|---|---|
| **RAG** | The assistant answers from a scheme-rules PDF in a vector database, with page citations |
| **Agent tools** | Deterministic tools for contribution maths, nomination validation, risk and cases; the model chooses when to use them |
| **MCP** | A pension service and a payments service, each a separate MCP server the agent discovers and calls |
| **A2A** | A separate verification agent, with its own agent card, assesses risk and vulnerability |
| **HITL** | The member confirms every payment and every nomination change; the bank step needs their own authorisation |

**User interface and interaction concepts**

| Concept | How the demo shows it |
|---|---|
| **Hybrid UI** (standard page plus assistant chat) | A "My pension" page with buttons, and a chat for natural-language requests, side by side |
| **Agent-to-user interaction patterns** | Streaming progress, tool-call visibility, structured interrupts that pause and resume the same run |
| **Native confirmation UI built from real arguments** | Payment and nomination cards rendered from the actual tool arguments, so a person approves exactly what will run |
| **Generative UI (stretch)** | An OpenUI-generated suggestion card with a deterministic native fallback, never used as the approval step |
| **Open UI standards (discussed, partly demonstrated)** | The pause/resume contract mirrors the interrupt model of agent-UI protocols; documented in `open-ui-standards.md` |
| **Transparency UI** | Activity panel (which source each step used: RAG, MCP, A2A, local, HITL), audit log, escalation queue for colleagues |

**Safety, identity and governance concepts**

| Concept | How the demo shows it |
|---|---|
| **Guardrails in code, not prompts** | A hook enforces confirmation before the two risky tools; server-side validation rejects bad data whatever the model says |
| **Identity and authorisation** | The signed-in member's ID is enforced by the application (a model cannot read another member's data); the member, not the assistant, authorises at the bank |
| **Least privilege** | The assistant cannot complete a payment or credit a pension; only the bank simulation and a service notification can |
| **Escalation and human hand-off** | High-risk and vulnerability cases create a case for a colleague instead of being processed |
| **Guidance versus advice boundary** | The assistant gives general information with citations and offers a human adviser; it never recommends |
| **Prompt-injection resistance** | Free text (beneficiary names, notes) is treated as data; tested |
| **Audit** | Every proposal, confirmation, payment event and escalation is recorded |

**Engineering concepts**

| Concept | How the demo shows it |
|---|---|
| **Deterministic where it matters** | Money, relief, limits, shares and risk scores come from tested code, not model text |
| **Idempotency and state machines** | A payment moves through defined states, resubmitting cannot pay twice, failed payments record nothing |
| **Service-to-service notification** | The payments service notifies the pension service on completion (a webhook stand-in) |
| **Structured outputs and contracts** | Typed tool schemas, an agent card, and explicit interrupt payloads |
| **Conversation memory** | Follow-ups change the pending request ("make it 2,500") |
| **Observability** | Tool-call visibility and logs per service |
| **Testing and evaluation** | Unit tests for rules and services, safety tests, import-boundary and neutrality checks, and scenario runs asserting final state |
| **Separation and replaceability** | Four processes that talk only through contracts, so any could move to its own repository or a managed agent platform |

**Constraints (agreed):**

- Use only the existing `.env`: the **Azure OpenAI** endpoint, key and deployments. No cloud-agent-platform credentials
  exist on this machine.
- Agent framework: **Strands**. UI: **Streamlit**, extended from the existing app.
- One repository, one Python package, **separate processes** (services talk only over MCP, A2A and two small
  internal or simulation endpoints).
- Mock data only. No real authentication, tax logic, regulation or persistence.
- Neutral wording: no client, vendor or product names in any file.

## 2. Architecture

```mermaid
flowchart LR
    MEMBER(["👤 MEMBER<br/>human"])
    COLLEAGUE(["🧑‍💼 COLLEAGUE<br/>human, a different person"])

    subgraph P1["PROCESS 1 · Streamlit app · port 8501"]
        UI["🖥️ INTERFACE<br/>pages, confirmation cards,<br/>mock bank panel"]
        ASSIST["🤖 AGENT<br/>Pension assistant<br/>Strands agent + safety guard"]
        LOCAL["🧰 LOCAL TOOLS ×6<br/>search_rules · calculate_contribution ·<br/>validate_nomination · assess_risk ·<br/>create_case · list_my_requests"]
        VDB[("📄 VECTOR DATABASE<br/>scheme rules, for RAG")]
    end

    subgraph P2["PROCESS 2 · port 8001"]
        PENSION["🔌 MCP SERVER<br/>Pension service<br/>3 tools · no AI inside"]
    end

    subgraph P3["PROCESS 3 · port 8002"]
        PAYMENTS["🔌 MCP SERVER<br/>Payments service<br/>2 tools · no AI inside"]
        BANK["🏦 BANK SIMULATION<br/>plain HTTP routes<br/>NOT tools"]
    end

    subgraph P4["PROCESS 4 · port 8003"]
        VERIFY["🤖 AGENT<br/>Verification agent<br/>A2A server · 1 skill"]
        SCORE["🧮 SCORING TOOL<br/>fixed rules, no AI"]
    end

    LLM["☁️ LANGUAGE MODEL<br/>Azure OpenAI"]

    MEMBER --> UI
    COLLEAGUE --> UI
    UI --> ASSIST
    ASSIST --> LOCAL
    LOCAL --> VDB
    ASSIST -- "MCP" --> PENSION
    ASSIST -- "MCP" --> PAYMENTS
    LOCAL -- "A2A, via assess_risk" --> VERIFY
    VERIFY --> SCORE
    UI -- "HTTP: member authorises at the bank" --> BANK
    UI -- "HTTP: colleague approves, internal route" --> PENSION
    PAYMENTS -. "HTTP: payment completed" .-> PENSION
    ASSIST --> LLM
    VERIFY --> LLM

    classDef agent fill:#FCEBD3,stroke:#B45309,stroke-width:3px,color:#14213D
    classDef mcp fill:#D5EDE9,stroke:#0F766E,stroke-width:3px,color:#14213D
    classDef local fill:#EEF2FF,stroke:#6366F1,stroke-width:2px,color:#14213D
    classDef human fill:#F3F4F6,stroke:#6B7280,stroke-width:2px,color:#14213D
    classDef plain fill:#FFFFFF,stroke:#9CA3AF,stroke-width:2px,stroke-dasharray:4 3,color:#14213D
    classDef ext fill:#E5E7EB,stroke:#6B7280,stroke-width:2px,color:#14213D
    class ASSIST,VERIFY agent
    class PENSION,PAYMENTS mcp
    class LOCAL,SCORE local
    class MEMBER,COLLEAGUE human
    class UI,BANK,VDB plain
    class LLM ext
```

**How to read it**

| Colour and label | What it is | Contains a language model? |
|---|---|---|
| 🤖 **AGENT** (amber) | Decides what to do next, by reasoning. There are exactly two: the **pension assistant** and the **verification agent** | **Yes** |
| 🔌 **MCP SERVER** (teal) | A plain tool server the assistant discovers and calls over the MCP protocol. **Not an agent** | **No** |
| 🧰 **LOCAL TOOLS / 🧮 SCORING TOOL** (blue) | Ordinary functions. Local tools run inside the app process and need no network. The scoring tool is the verification agent's own rules | **No** |
| 👤 / 🧑‍💼 (grey) | People. The colleague is always a different person from the member | n/a |
| 🖥️ / 🏦 / 📄 (dashed) | Interface, bank simulation and database. Not tools, not agents | **No** |
| ☁️ **LANGUAGE MODEL** | The Azure OpenAI service that the two agents call to reason | It **is** the model |

| Line | Protocol | Meaning |
|---|---|---|
| `MCP` | Model Context Protocol | The assistant calls a tool on a tool server |
| `A2A` | Agent-to-Agent protocol | One agent asks another agent for help |
| `HTTP` | Plain web request | Internal routes the assistant **cannot** call: the bank decision, a colleague's approval, the payment-completed notification |

Rules that keep it honest:

- The processes share **no Python objects**.
- The **assistant cannot authorise a payment**: only the bank simulation endpoint, called by the UI after the member
  clicks, can complete one.
- The **assistant cannot credit a pension**: the payments service notifies the pension service when a payment
  completes (a stand-in for a payment-provider webhook).
- The **signed-in member's ID is enforced by the application**, which overrides any `member_id` the model supplies.
- The **confirmation gate is in code** (a hook before the two risky tools), not in the prompt.

## 3. User interface design

**Decision: a hybrid of a standard app page and an assistant chat.** Buttons start the common tasks, chat handles messy
natural-language requests, and structured cards handle the moments that matter.

```
+--------------------------------------------------------------------------------+
| Sidebar:  Sign in as [Alex Morgan v]   View: (o) Customer  ( ) Colleague       |
+----------------------------------------+---------------------------------------+
|  MY PENSION                            |  ASSISTANT                            |
|                                        |  ----------------------------------   |
|  Pot value          £48,250.00         |  You: I've had a £3,000 bonus...      |
|  Added this year   £5,000.00 / 40,000 |  Assistant: Checking the rules...     |
|                                        |   [activity: RAG, MCP, A2A ...]       |
|  Beneficiaries                         |                                       |
|   Sam Morgan (sibling)        100%     |  +---- CONFIRM PAYMENT ------------+   |
|                                        |  | Pay £3,000.00 from Current 4821 |   |
|  Linked accounts                       |  | Relief (illustration) £750.00   |   |
|   Current 4821    Savings 9915         |  | Total added £3,750.00           |   |
|                                        |  | Risk: Low                       |   |
|  [Make a one-off contribution]         |  | [Confirm] [Edit amount] [Cancel]|   |
|  [Update beneficiaries]                |  +---------------------------------+   |
|                                        |  type a message...             [Send] |
+----------------------------------------+---------------------------------------+
| Expanders: Activity panel | Audit log | (Colleague view: Case queue)            |
+--------------------------------------------------------------------------------+
```

| UI element | Native or generated | Why |
|---|---|---|
| Pension overview, nominations table, linked accounts | Native Streamlit | Deterministic data |
| Buttons "Make a one-off contribution" / "Update beneficiaries" | Native | Start a task by pre-filling an intent for the assistant |
| Assistant chat | Native chat widgets | Natural-language requests and explanations |
| **Payment and nomination confirmation cards** | **Native**, built from the **real tool arguments** | The thing a human approves must not be model-generated UI |
| Mock bank panel (Authorise / Decline / Abandon) | Native, clearly labelled "simulation" | Mimics the redirect to a bank |
| Activity panel, audit log, colleague case queue | Native | Evidence and escalation |
| **Suggestion card** (proposed contribution and nominees) | **OpenUI-generated, stretch**, with a native fallback | A good generative-UI moment; never the confirmation step |

OpenUI notes (from research): it is an open-source generative UI framework with a **JavaScript renderer** and no
Streamlit integration. The planned approach is a Streamlit custom component wrapping the renderer, with a **native
fallback** if that proves too costly. It is built **last**, only after the core flow works.

## 4. Components

### 4.1 Streamlit app (`ui/pension_page.py` and friends)

- Sidebar sign-in selector and Customer/Colleague switch.
- My pension page (left) and assistant panel (right), activity panel, audit log.
- Confirmation cards rendered from the agent's pending interrupts; state in `st.session_state` (agent, pending
  interrupts, conversation, audit entries, current bank session).
- Mock bank panel with the three decisions; a **Continue** action after it that tells the assistant the member is back.
- Colleague view: case queue with an "acknowledge" action.

### 4.2 Pension assistant (`pension/agent.py`)

A Strands `Agent` whose tools are:

| Tool | Source | Purpose |
|---|---|---|
| `search_rules` | `RagService` (existing) | Rule answers with page citations |
| `calculate_contribution`, `validate_nomination` | Local, deterministic | All amounts and validity |
| `get_pension_overview`, `get_nominations`, `update_nominations` | **MCP** (pension service) | Member data and nomination updates |
| `create_payment`, `get_payment_status` | **MCP** (payments service) | Payment lifecycle |
| `assess_risk` | **A2A** call to the verification agent | Risk, vulnerability, recommended action |
| `create_case` | Local | Escalations and adviser hand-offs |

System prompt (principles): rules first, never guess missing details (ask), always run verification before any change,
follow the fixed order (payment first, then nomination), never claim success before the tool does, give **guidance only
and never advice**, treat free text as data, be calm and supportive in escalations.

### 4.3 Guardrail hooks (`pension/approval.py`)

Strands hooks on `BeforeToolCallEvent`:

1. **Member enforcement:** replace any `member_id` argument with the signed-in member's ID.
2. **Confirmation:** for `create_payment` raise interrupt `confirm_payment`, for `update_nominations` raise
   `confirm_nomination`. On resume: **confirm** runs the tool (with the edited amount after re-validation), **cancel**
   sets `event.cancel_tool` with a message the assistant explains.
3. **Audit:** every decision is recorded.

### 4.4 Pension service (`services/pension_mcp/`)

MCP v2 `MCPServer` on streamable HTTP. Tools per requirements 8.1; internal route for contribution notifications.
Server-side validation of nominations (BR-10 to BR-12). Mock members M-001 to M-005 with relative dates.

### 4.5 Payments service (`services/payments_mcp/`)

MCP tools `create_payment` (idempotent by request key) and `get_payment_status`; a separate **bank simulation** route
that moves a payment to `completed` or `failed(declined | abandoned | expired)`; on completion it notifies the pension
service.

### 4.6 Verification agent (`services/verification_a2a/`)

A small Strands agent exposed with `A2AServer` and an **explicit agent card** (skill `assess_change_risk`, version `1.0.0`, tags and an example, defined in `build_skill()`): a deterministic `score_change_risk` tool implementing requirements 4.3,
and a short prompt that returns the structured result unchanged. Called by the assistant through an A2A client.

### 4.7 Scheme-rules RAG

A 2 to 3 page PDF generated for the demo (fictional "Kestrel Pensions" rules, BR-1 to BR-17 in plain language), indexed with
the existing `RagService` into a dedicated collection. PDF-only: no web fallback.

### 4.8 Run script (`scripts/run_demo.sh`)

Starts pension service, payments service, verification agent and Streamlit; waits for health; stops all on exit; a
**reset** option restores demo data.

## 5. What was verified about the APIs

Checked by reading the **installed** packages (not documentation):

| Item | Finding |
|---|---|
| Strands | `strands-agents` **1.69.0**, A2A extra installed with `pip` |
| HITL | `strands.interrupt`: a `BeforeToolCallEvent` hook calls `event.interrupt(name, reason=...)`; the result has `stop_reason == "interrupt"` and `result.interrupts`; resume with `[{"interruptResponse": {"interruptId": id, "response": value}}]`; `event.cancel_tool = "message"` rejects a call |
| MCP SDK | `mcp` **2.3.0**; server class `mcp.server.mcpserver.MCPServer` (**not** the old `FastMCP` path); `run(transport="streamable-http")` |
| Strands MCP client | `MCPClient(url=..., headers=...)` builds a streamable-HTTP transport |
| A2A | `A2AServer(agent, host, port, skills)` with `serve()`; `A2AAgent(endpoint, ...)` client with `invoke_async` and `stream_async` |
| Model | The existing `OpenAIResponsesModel` against the Azure `/openai/v1/` endpoint already works |
| Streamlit | Custom components v2 support bidirectional communication (relevant only for the OpenUI stretch) |

**Proven by the step-0 spikes (run on this machine against the Azure model):**

| Spike | Result |
|---|---|
| Hook with **MCP tools** | The `BeforeToolCallEvent` hook fires for MCP-provided tools. The hook can **rewrite `tool_use["input"]`**: a model-supplied `member_id` of `"ME"` or another member's ID was replaced with the signed-in member's ID, and the MCP server received the overridden value |
| Interrupt, resume, edit, cancel | `event.interrupt(...)` stops the run with `stop_reason == "interrupt"`; resuming with `interruptResponse` continues the **same run**. An **edited amount** reached the server (3000 became 2500). A **cancel** sets an error result and the payment is never made. The hook runs again on resume, and the second `interrupt()` call returns the answer |
| **Two sequential confirmations** | Payment confirmation then nomination confirmation worked in one conversation, in the right order, each resumed separately |
| **A2A** | A Strands agent served with `A2AServer` on this Python version and Azure model works; the agent card is at `/.well-known/agent-card.json` with skills derived from the agent's tools; `A2AAgent.invoke_async` returns text that `str()` converts to the JSON; scoring results were correct (Riley 100/high, Alex 0/low) |
| **MCP client in Streamlit** | One `MCPClient` started once and held in `st.session_state` works across repeated reruns on Streamlit's script threads (tested with `AppTest`) |

**Lessons that shape the build:**

- Tell the model that `member_id` is always the literal `ME`; otherwise it gets confused when the hook silently changes it.
- After the member **edits** an amount, the model apologised for "submitting £2,500 instead of £3,000". The prompt must say members can edit amounts and the assistant must report what was actually paid. The hook may also add the edit to the tool result.
- The model called a read tool repeatedly without need: tool descriptions and the prompt should say "once".
- Request keys for payments come from the **hook** (derived from the tool-use ID), not from the model: a resume keeps the same key (idempotent), a retry gets a new one.
- Verification is also enforced **in code**: the hook refuses a risky tool if no verification result exists, or the latest one says escalate.

**Still unverified:** that an Azure model reliably produces valid OpenUI Lang (stretch only).

## 6. File layout

One package, one `pyproject.toml`; the services only talk through contracts, so each could later move to its own
repository.

```
src/ai_chat_2026_12/
  ... existing code (config, clients, bootstrap, chat/, rag/, ui/) ...
  pension/
    agent.py              # builds the assistant: tools, MCP clients, A2A client, hooks, prompt
    approval.py           # member enforcement + confirmation hook + audit log
    tools.py              # calculate_contribution, validate_nomination, assess_risk, create_case
    rules.py              # ALL business-rule constants and pure functions (single source of truth)
    cases.py              # in-memory case queue
    scheme_rules.pdf      # generated fictional rules document (RAG)
  services/
    pension_mcp/{server.py, data.py}
    payments_mcp/{server.py, bank.py, data.py}
    verification_a2a/{server.py, scoring.py}
  ui/
    pension_page.py       # My pension + assistant + cards + bank panel
    colleague_page.py     # case queue
    cards.py              # confirmation card renderers
scripts/
  run_demo.sh
  make_scheme_pdf.py
tests/
  test_rules.py  test_scoring.py  test_pension_service.py  test_payments_service.py
  test_approval.py  test_import_boundary.py  test_neutrality.py
docs/
  pension-assistant-requirements.md  pension-assistant-plan.md
```

`rules.py` is imported by the app and the services' validation, but **services never import UI or each other**
(`rules.py` is pure and shared only through a small, explicit module, or duplicated through the contract if a strict split
is required later).

## 7. Build order

Riskiest pieces first. Each step is **proven in isolation** before wiring, with the proof listed.

| Step | Work | Proof |
|---|---|---|
| **0** | **Spikes** in throwaway scripts: hook with an MCP tool and argument override; two sequential interrupts; A2A server + client with the Azure model; MCP client reuse across calls | Each prints the expected behaviour. Failures change the design **before** building on them |
| **1** | `rules.py` + unit tests (contribution maths, nomination validation, scoring weights, boundaries) | `pytest` green |
| **2** | Pension service (MCP) + mock data + internal notification route | Tests; a separate MCP client lists and calls the tools |
| **3** | Payments service (MCP + bank simulation + notify) | Tests: idempotency, state transitions, only the bank route completes, completed credits once, failed credits nothing |
| **4** | Verification agent over A2A + scoring | Agent card readable; Alex 0, Jamie 30, Riley 100, vulnerability escalates |
| **5** | Scheme-rules PDF + RAG index | Page-cited answers for contribution, nomination and guidance questions |
| **6** | Assistant wiring + hooks + audit, run **S1 to S5 in the terminal** | Final-state assertions for each scenario |
| **7** | Streamlit UI: pension page, chat, cards, bank panel, activity, audit, colleague queue | S1 to S5 in the browser |
| **8** | Edge tests T1 to T12, safety tests, import and neutrality checks | All green |
| **9** | Run script, reset, polish, docs update, rehearsal x2, **fallback video** | Cold start to a clean demo in under 5 minutes |
| **10** | **Stretch:** OpenUI suggestion card (component, with native fallback), S5 polish | Works, or fallback is shown |

**If something slips, cut in this order:** step 10, then S5 polish, then S3's polish, then the A2A hop (replace with a
local agent-as-tool and say so). **Never cut:** the confirmation gate, the payments state machine, or MCP.

**Decision points:** after step 0 (any spike failing changes the design), after step 6 (core agent works in the
terminal), and after step 7 (UI complete: freeze features and only fix bugs).

## 8. The 5-minute demo script

| Time | What happens | What to say |
|---|---|---|
| 0:00 | Show **My pension** (signed in as Alex). Click **Make a one-off contribution**, then type the S1 request | "A member says what they want in their own words." |
| 0:40 | Activity panel fills: rules (RAG, with citation), overview and nominations (MCP), verification (A2A), calculation (local) | "Rules from a document, data from services, risk from another agent." |
| 1:20 | **Payment confirmation card**: edit nothing, confirm | "The assistant prepares; the member decides. The numbers come from code, not the model." |
| 1:50 | **Mock bank panel**: Authorise, Continue. Status completed, pot updates | "The assistant can't pay by itself: the bank step is the member's." |
| 2:30 | **Nomination card** (before and after): confirm. Show the expression-of-wish note | "Another human check, on a decision that matters to a family." |
| 3:00 | **S2:** a new £2,000 payment, **Abandon** at the bank. Nothing recorded | "If anything goes wrong, nothing moves, and it says so honestly." |
| 3:40 | Switch to Riley, **S3**: high risk, escalated. Switch to Colleague view and show the case | "A second agent catches a risky pattern and a human takes over." |
| 4:20 | Show the audit log and the architecture slide | "Four processes, three protocols: MCP, A2A and the human gate." |
| 4:40 | Close: what was tested (RAG, tools, MCP, A2A, HITL) and what production would add | "Production adds real authentication, durable approvals and monitoring." |

If time allows, **S4** (guidance boundary) can replace the architecture slide. **Fallbacks:** a recorded video,
screenshots of the cards and queue, and seeded data so the run is identical every time.

## 9. Test plan

| Area | Test |
|---|---|
| Rules | Contribution bounds (£99.99, £100, £10,000, £10,000.01); gross and relief rounding; annual limit (Alex, Dana); nomination totals, count, duplicates, minors |
| Scoring | Alex 0, Jamie 30, Riley 100; boundaries 29/30 and 59/60; vulnerability forces escalate |
| Pension service | Overview, nominations, valid and invalid updates, needs-review case |
| Payments service | Valid create, out of range, wrong account, name mismatch, **idempotent repeat**, only the bank route completes, completed credits once, failed credits nothing |
| Hooks | Member override; non-risky pass-through; the two interrupts; confirm, edit (valid and invalid), cancel; audit entries |
| Safety | No path to `create_payment` or `update_nominations` without a recorded confirmation |
| Boundaries | UI and app code do not import service modules; no client, vendor or customer names (grep) |
| Integration (manual or harness) | S1 to S5 and T1 to T12 asserting **final state and expected tool calls**, not wording |

Unit tests run without network. Integration runs need the four processes and Azure OpenAI.

## 10. Risks and mitigations

| Risk | Likelihood | Mitigation |
|---|---|---|
| A spike fails (hook with MCP tools, A2A, MCP client in Streamlit) | Medium | Step 0 runs them first; fallbacks: wrap MCP tools locally, replace A2A with a local agent-as-tool |
| Streamlit reruns break pause and resume | Medium | State in `session_state`; render cards from pending interrupts; rehearse |
| Two sequential interrupts in one run misbehave | Medium | Spike; fallback: treat nomination as a second run |
| Model misreads amounts or shares | Medium | Tool-computed values on cards; member confirms or edits; T4, T6 |
| Reads as regulated advice | Medium | BR-16/17, S4, wording review, "illustrative" labels |
| Azure rate limits during the demo | Low-Medium | Warm up; short prompts; recorded fallback |
| Scope creep | High | The cut list in section 7 |
| Dependency trouble (Poetry cannot resolve Strands) | Known | Installed with `pip` in the Poetry environment; record extras in `pyproject.toml` |

## 11. Out of scope: cloud agent platform

- **Not used live.** No cloud credentials exist on this machine and the constraint is to use only the existing `.env`.
- The pension service, payments service and verification agent are **self-contained services behind protocol
  boundaries**, which is what a managed agent platform would host. Moving them later means adding that platform's SDK
  entry point and deployment configuration. See [agentic-platform-on-aws.md](agentic-platform-on-aws.md).
- In the demo it can be **mentioned** as the production hosting path without being claimed as running.

## 12. Decisions and defaults

| Decision | Default |
|---|---|
| UI | **Hybrid:** standard page with buttons, plus assistant chat and native confirmation cards |
| Combined request order | Payment first, then nomination, each with its own confirmation |
| After a failed payment | Ask the member; the nomination is a separate confirmation |
| High-risk verdict | No override |
| S5 (vulnerability) | Test-only unless time allows |
| OpenUI | Stretch, last, with a native fallback; never the confirmation step |
| Policy PDF | Matches the rules exactly, plus one deliberate gap for a single "not covered" test |
| Colleague view | Simple queue with an acknowledge action |

## 13. Definition of done

- [ ] S1 to S4 run end to end from a cold start with `scripts/run_demo.sh`; S5 works or is shown as a test
- [ ] RAG answers cite scheme-rules pages
- [ ] Four separate processes; the app talks to them only over MCP and A2A; the bank step is the member's
- [ ] Confirmation cards show the **real tool arguments**; confirm, edit and cancel all work; nothing happens without confirmation
- [ ] A failed or abandoned payment records nothing and the assistant says so honestly
- [ ] High-risk and vulnerability cases appear in the colleague queue
- [ ] The audit log records every decision
- [ ] `pytest` passes and `ruff check .` is clean; the import-boundary and neutrality tests pass
- [ ] The demo runs in under 5 minutes, rehearsed twice, with a fallback video
- [ ] `docs/architecture.md` and `docs/project-structure.md` updated for the new pieces

## 14. Build status and how to run it

### How to run

```bash
scripts/run_demo.sh             # starts pension service, payments service, verification agent, then the app
scripts/run_demo.sh --reset     # same, and restores the fictional demo data first
STREAMLIT_PORT=8502 scripts/run_demo.sh
```

Open the printed URL, **My pension** is the default page. Use **Sign in as** in the sidebar and the **Demo prompts**
expander for ready-to-paste messages. Logs go to `.run/`. `Ctrl-C` stops what the script started (it reuses services that
are already running).

Checks:

```bash
poetry run pytest                          # unit, safety, UI and (when services run) integration tests
poetry run ruff check .
poetry run python scripts/run_scenarios.py          # S1 to S5 against the live services and model, asserting final state
poetry run python scripts/run_edge_scenarios.py     # edge conversations (T1, T3 to T8, T10, T11) live
poetry run python scripts/run_approval_scenario.py  # under-18 request: one case, colleague approves, beneficiary appears
poetry run python scripts/run_ui_scenario.py        # S1 through the real page, clicking every card
```

### Status by step

| Step | Result |
|---|---|
| 0. Spikes | Done. All five unverified pieces proven (section 5) |
| 1. Rules + tests | Done: `pension/rules.py`, one source of truth for all limits, relief, nominations and scoring |
| 2. Pension service | Done: MCP tools plus internal routes; 8 unit tests |
| 3. Payments service | Done: idempotent create, bank-only completion, notification on completion, expiry; 17 unit tests |
| 4. Verification agent | Done: Strands agent over A2A with a deterministic scoring tool |
| 5. Scheme-rules PDF + RAG | Done: generated 3-page PDF, indexed into its **own collection** (`PensionSchemeRules`), page-cited answers |
| 6. Assistant + guard hook | Done; **S1 to S5 pass live** against the real services and Azure model |
| 7. Streamlit UI | Done: My pension page, assistant, native confirmation cards, mock bank panel, activity panel, audit log with CSV download, colleague queue, demo prompts, reset |
| 8. Edge and safety tests | Done: deterministic parts unit tested; **edge conversations T1, T3 to T8, T10, T11 run live** with `scripts/run_edge_scenarios.py` (T2, T9 and T12 are covered by unit and UI tests instead) |
| 9. Run script, docs | Done. **Rehearsal and the fallback video are still to do (by you)** |
| 9b. Small should-haves | Done: **Clear conversation** button, retrieved rules text in the activity panel, no-re-resume and stopped-service UI tests, regression test for the `get_rag` signature |
| 10. OpenUI suggestion card | **Not started** (stretch). The native flow is complete without it |

### Test coverage (all passing)

- Rules, scoring and nominations: 20 unit tests. Pension service: 12. Payments service: 17. Verification tool and agent card: 3. Case queue: 7.
- Total: **199 tests** at the time of writing, all passing. Run `poetry run pytest` for the current count: this list can fall behind. It includes the existing chunking, config and RAG-service tests.
- Guard hook: 35 tests (member override, every refusal path, confirm/edit/cancel, anything other than an explicit confirm
  cancels, audit and activity trail).
- Local tools: 17, including unusable or unreachable verification replies never allowing a change.
- Scheme PDF and its agreement with the code constants: 5. Neutrality (no client or vendor names): 1.
- Architecture boundaries (no cross-imports, internal routes not agent tools): 3.
- Services over real HTTP/MCP: 4 (skipped automatically when services are down).
- UI (headless, scripted assistant): 29, including clear conversation, no second resume, retrieved text, stopped service,
  colleague decisions, a queue shared between browser sessions, per-member conversations and refresh resuming.
- Added later: error handling (21: malformed requests, logging, plain-language failures), the Case queue badge (8), and documentation freshness (4).
- **Live runs:** S1 to S5 through the terminal harness, and S1 through the real page clicking every card.

### Where reality differs from the plan

| Plan | What was built |
|---|---|
| `pension/scheme_rules.pdf` as a hand-written file | Generated by `scripts/make_scheme_pdf.py` (fpdf2) so the document and the code constants stay in step; a test checks they agree |
| Verification called "once per change" | One `assess_risk` call covers both the payment and the nomination when both are requested (prompt rule); the guard still refuses if the verified amount or proposal differs from what is executed |
| Request keys by the model | Set by the guard hook from the tool-use ID; the model passes a placeholder |
| Bank "Continue" action | The bank panel decision sends the "I have finished at my bank" message automatically (simulating the redirect back) |
| `rules.py` shared by services | Services import only the pure `rules` and `mock_data` modules; they never import the UI or each other (test enforced) |
| Colleague view as a switch | Separate **Case queue** page; audit, activity and cases are shared across signed-in members for the session |
| Default page | **My pension** is now the default page of the app (Chat and Agentic RAG remain) |

### Known limitations

- Single user per browser session; state is in memory (restarting the app or services resets it).
- The mock bank is a button panel, not a redirect; payments expire after 15 minutes in the simulation.
- Wording from the model varies between runs, so the harness asserts final **state and tool calls**, not exact text.
- A short pause remains when the member must go to the bank: the assistant waits for the member's "finished" signal.
- S1 takes roughly 30 to 50 seconds end to end because each step is a model call; rehearse and warm up the endpoint.
- Not covered by automated tests: the text of the model's replies (the harnesses assert state and tool calls). Edge
  conversations are run by a script, not by `pytest`, because they need the live model.
- The assistant sometimes repeats the same read-only lookup several times when it is refused another member's data
  (harmless: the guard overwrites the member ID every time), which costs a few seconds.
- A long-running app does not reload changed modules reliably: **restart the app after code changes** (the error
  "get_rag() takes 0 positional arguments" came from exactly this).

### Changes made after the first hands-on trial

Trying the demo exposed gaps that the original requirements did not cover. All are fixed and tested.

| What was seen | Cause | Fix |
|---|---|---|
| "Acknowledge" on a beneficiary-under-18 case changed nothing; the beneficiary was never added | Cases were only a hand-over: there was no decision step and nothing to apply | **Colleague decisions**: Acknowledge (still open), **Approve and apply** (applies the member's complete proposal through an internal pension-service route that is not an agent tool), Reject, or Mark resolved. Approval is refused if the member's nominations changed since the request. Every action is audited with the colleague's name |
| The member could click Acknowledge | The page had no notion of who was acting | **Separate fictional colleagues** (selected on the Case queue page). A case can **never be acknowledged or decided by the member who raised it** (enforced in the case queue, tested) |
| Two cases (C-001, C-002) for one request | The assistant raised a case before it had the full proposal, then again | `create_case` for an under-18 beneficiary **requires the complete, valid proposal**, stores it, and a new open case of the same type for the same member **supersedes** the older one. Prompt updated |
| Another colleague saw an empty queue | Cases lived in one browser session | The case queue, audit log and activity trail are **shared by all browser sessions** of the running app |
| The assistant "forgot" the request after switching member or refreshing | Conversations lived in the browser session | **Conversations are kept in a process-wide store** per member: switching member and **refreshing the browser both resume** the chat, the assistant's memory, a waiting confirmation card and the bank step |
| Members could not tell what happened to a request | No feedback path | A **Your requests** panel on My pension (received, in review, approved, rejected, with the colleague's note) and a `list_my_requests` tool so the member can ask the assistant |
| Cramped layout, values cut off, empty space on the left | A narrow-page style from the first chat page applied everywhere | **Per-page width**: wide for the pension pages, narrow for chat pages; metrics no longer truncate; bordered cards; scrollable chat area so confirmation cards stay in view |
| "get_rag() takes 0 positional arguments" | A long-running app held an older module | Restart after code changes; regression test on the signature |

Updated rule: **BR-12** now reads "a beneficiary under 18 needs a colleague's review. The assistant does not apply it. It raises one case containing the complete proposal. If a colleague approves, the proposal is applied; if they reject it, nothing changes."

What is still true of a PoC: the services keep data **in memory**, so restarting a service resets its data (balances, nominations, payments); there are no real logins (the colleague selector and the member selector are demo switches); and one member is assumed to be driven by one person at a time.

### Where the policies live and how to change them

| What | Where |
|---|---|
| The numbers the code **enforces** (limits, relief rate, share rules, risk weights) | `src/ai_chat_2026_12/pension/rules.py`: the single source of truth for behaviour |
| The policy **text** the assistant quotes and cites | `scripts/make_scheme_pdf.py` generates `src/ai_chat_2026_12/pension/scheme_rules.pdf` |
| The searchable copy | The `PensionSchemeRules` collection in the embedded vector database (`.weaviate_data/`, port 8079): 5 chunks, 1536-number vectors, each with its page number |

To change a rule: edit **both** `rules.py` (behaviour) and `make_scheme_pdf.py` (what the assistant says), then run
`poetry run python scripts/make_scheme_pdf.py` and `poetry run python scripts/index_scheme_rules.py --force`. Changing only
the PDF changes what the assistant *says* but not what the system *allows*; `tests/test_scheme_pdf.py` fails if the two
disagree on the main figures. `index_scheme_rules.py --show` prints what is stored. The page also indexes the PDF
automatically the first time if the collection is empty (`ensure_indexed()`).
