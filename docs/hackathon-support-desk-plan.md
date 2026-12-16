# Hackathon plan: Support Resolution Desk

> **Fallback only.** The primary hackathon use case is now the pension management assistant: see [pension-assistant-plan.md](pension-assistant-plan.md). This document is kept as an alternative with the same architecture.

**Status: plan only. Nothing in this document has been built yet.** The use case itself (rules, data, scenarios,
interface contracts and acceptance tests) is specified in
[hackathon-support-desk-requirements.md](hackathon-support-desk-requirements.md).

A 5-minute demo of an agentic application that uses **RAG, agent tools, MCP, A2A and human-in-the-loop (HITL)**
together, built in this repository with **Strands**, using **only the credentials already in `.env`** (Azure OpenAI).
It is a demo: mock data, local processes, nothing special.

## Contents

1. [Goal and constraints](#1-goal-and-constraints)
2. [The use case](#2-the-use-case)
3. [Architecture](#3-architecture)
4. [Components](#4-components)
5. [What I verified about the APIs](#5-what-i-verified-about-the-apis)
6. [File layout](#6-file-layout)
7. [Build order](#7-build-order)
8. [The 5-minute demo script](#8-the-5-minute-demo-script)
9. [Test plan](#9-test-plan)
10. [Risks and mitigations](#10-risks-and-mitigations)
11. [AgentCore: what is and is not in scope](#11-agentcore-what-is-and-is-not-in-scope)
12. [Open questions](#12-open-questions)
13. [Definition of done](#13-definition-of-done)

---

## 1. Goal and constraints

**Goal:** show that one small application can combine every concept the hackathon is about, in a form a judge can
follow in five minutes.

| Concept | How the demo shows it |
|---|---|
| **RAG** | The agent answers refund-policy questions from a PDF, with page citations |
| **Agent tools** | The agent chooses among tools: policy search, order lookup, refund calculation |
| **MCP** | Order data and the refund action live in a separate **MCP server** that the agent connects to |
| **A2A** | A separate **fraud-check agent** is called by the main agent over A2A |
| **HITL** | Issuing a refund pauses for a human to **approve, edit or reject** |

**Constraints (agreed):**

- Use only what works with the existing `.env`: the **Azure OpenAI** endpoint, key and deployments. **No AWS
  credentials** are available on this machine (no AWS CLI, no `~/.aws`).
- Single repository, single Python package (see [section 6](#6-file-layout)). Separate **processes**, not separate repos.
- Mock data only. No production concerns (no real auth, no durability, no deployment).
- Strands is the agent framework. The Streamlit UI already exists.

## 2. The use case

A customer-support agent resolves refund requests.

> *"Customer says order 1042 arrived damaged and wants a refund."*

The agent:

1. Looks up the refund **policy** (RAG) to see what applies.
2. Fetches the **order** from the Orders MCP server.
3. Asks the **fraud-check agent** (A2A) for a risk assessment.
4. Calculates the eligible refund amount.
5. **Pauses** and shows a human an approval card with the exact refund it intends to issue.
6. After approval (possibly with an edited amount), calls `issue_refund` on the MCP server.
7. Replies to the customer with a summary and policy citation.

A second scenario shows the **safe path**: a high-risk order where the fraud agent flags risk, so the agent declines to
refund and escalates to a human.

## 3. Architecture

```mermaid
flowchart LR
    H["Human reviewer"] --> UI

    subgraph P1["Process 1: Streamlit app (port 8501)"]
        UI["Desk page<br/>chat + approval card"]
        AG["Resolution agent (Strands)<br/>+ approval hook"]
        RAG["search_policy tool<br/>(RagService, Weaviate)"]
        CALC["calculate_refund tool"]
        UI --> AG
        AG --> RAG
        AG --> CALC
    end

    subgraph P2["Process 2: Orders MCP server (port 8001)"]
        MCP["get_order<br/>issue_refund"]
        DB[("mock orders")]
        MCP --- DB
    end

    subgraph P3["Process 3: Fraud-check agent (port 8002)"]
        FA["Fraud agent (Strands)<br/>served over A2A"]
        SC["risk-scoring tool"]
        FA --> SC
    end

    AG -- "MCP (streamable HTTP)" --> MCP
    AG -- "A2A" --> FA
    AG -. "interrupt before issue_refund" .-> UI
    AZ[("Azure OpenAI<br/>chat + embeddings")]
    AG --> AZ
    FA --> AZ
    RAG --> AZ
```

Rules that keep it honest:

- The three processes share **no Python objects**. They talk only over MCP and A2A.
- The approval gate is on the **agent side**, so the MCP server cannot be tricked into issuing a refund by a
  prompt: the gate sits before the tool call.
- The fraud agent can use a cheaper or different model deployment than the main agent (optional).

## 4. Components

### 4.1 Streamlit desk page (`ui/desk_page.py`)

- Chat input and message history (reuse `ui/components.py`).
- A **pending approval card** shown when the agent returns an interrupt: order ID, customer, original amount, proposed
  refund, reason, fraud risk, with **Approve**, **Edit amount** and **Reject** controls.
- A small **activity panel** listing tool calls (policy search, MCP calls, A2A call) so the audience can see what
  happened. This doubles as the audit log.
- State in `st.session_state`: the agent, the pending interrupts, the conversation, and the audit entries.

### 4.2 Resolution agent (`desk/agent.py`)

A Strands `Agent` with these tools:

| Tool | Source | Purpose |
|---|---|---|
| `search_policy` | `RagService.search_text` over a refund-policy PDF (existing code) | RAG with page citations |
| `calculate_refund` | A small local tool | Deterministic eligible-amount calculation (so the number is not left to the model) |
| `get_order`, `issue_refund` | **MCP tools** from the Orders server | Order lookup and the risky write |
| `check_fraud` | A small tool wrapping an **A2A client** call to the fraud agent | Risk assessment from another agent |

System prompt: always check the policy first, look up the order, check fraud, calculate, then request a refund; never
issue a refund without approval; cite policy pages; escalate when risk is high.

### 4.3 Approval gate (`desk/approval.py`)

A Strands **hook** on `BeforeToolCallEvent`:

- When the tool is `issue_refund`, call `event.interrupt("approve_refund", reason={...order, amount, risk...})`.
- On resume, read the human's response: **approve** (use the original arguments), **edit** (use the edited amount), or
  **reject** (set `event.cancel_tool` with a message so the agent can explain and escalate).
- Write every decision to an in-memory **audit log** (who, what, when, arguments).

**Important:** the approval card must show the **actual tool arguments**, not the model's prose summary, so the human
approves exactly what will execute.

### 4.4 Orders MCP server (`services/orders_mcp/`)

- Built with the **MCP v2 Python SDK** (`mcp.server.mcpserver.MCPServer`), streamable-HTTP transport on port 8001.
- Tools: `get_order(order_id)` and `issue_refund(order_id, amount, reason)`.
- Mock data: a handful of orders, including one normal, one damaged-item and one suspicious (for the fraud scenario).
- `issue_refund` validates inputs (amount not above the order total, one refund per order) and is **idempotent**: the
  same request does not refund twice.
- Clear tool descriptions (they are prompts to the model).

### 4.5 Fraud-check agent (`services/fraud_a2a/`)

- A small Strands `Agent` with a deterministic `score_order_risk` tool (rule-based mock scoring: new account, large
  amount, repeated refunds, mismatched address) and a short system prompt that returns a structured verdict.
- Exposed with Strands' **`A2AServer`** on port 8002 (agent card, skills).
- Called from the resolution agent through Strands' **`A2AAgent`** client.

### 4.6 Policy RAG

- A short, realistic **refund-policy PDF** (2 to 3 pages) written for the demo, containing clear rules: time limits,
  damaged-item rules, refund caps, when fraud review is required.
- Indexed with the existing `RagService` (embeddings through Azure OpenAI, vectors in embedded Weaviate).
- Reuses the web-fallback? **No**: keep the demo PDF-only so the policy is the single source of truth.

### 4.7 Run script (`scripts/run_demo.sh`)

Starts the MCP server, the fraud agent and Streamlit, waits for health, and stops them all on exit. (Docker Compose is
not an option on this machine.)

## 5. What I verified about the APIs

Checked by reading the **installed** packages (not documentation), so they match what will actually run:

| Item | Finding |
|---|---|
| **Strands** | `strands-agents` **1.69.0** installed; A2A extra installed with `pip` (`strands-agents[a2a]`) |
| **HITL** | `strands.interrupt` exists. A hook on `BeforeToolCallEvent` calls `event.interrupt(name, reason=...)`; the result has `stop_reason == "interrupt"` and `result.interrupts`; resume by calling the agent with `[{"interruptResponse": {"interruptId": id, "response": value}}]`; a rejected call can set `event.cancel_tool = "message"`. Interrupts are session-managed between the return and the response |
| **MCP SDK** | `mcp` **2.3.0**: the server class is `mcp.server.mcpserver.MCPServer` (**not** the old `FastMCP` path); `MCPServer.run(transport="streamable-http")`, decorator `@server.tool` |
| **Strands MCP client** | `strands.tools.mcp.MCPClient(url=..., headers=..., ...)` builds a streamable-HTTP transport from a URL |
| **A2A server** | `strands.multiagent.a2a.A2AServer(agent, host=..., port=..., skills=...)` with `serve()` and `to_fastapi_app()` |
| **A2A client** | `strands.agent.a2a_agent.A2AAgent(endpoint, name=..., timeout=...)` with `invoke_async` / `stream_async` and `get_agent_card` |
| **Model** | The existing `OpenAIResponsesModel` against the Azure `/openai/v1/` endpoint already works (used by the RAG agent) |
| **Credentials** | `.env` has the Azure OpenAI endpoint, key, chat deployment and (added earlier) the embedding deployment |

**Not yet verified** (to be proven in the first build steps, see section 7):

- That the interrupt hook fires correctly for **MCP-provided tools** (it should, since they are ordinary tools).
- The exact lifecycle of an `MCPClient` inside a long-lived Streamlit session (how and when to open and close it).
- That the A2A server and client work end to end with the Azure-backed model on this Python version (3.15).
- How Strands' `A2AAgent` result maps to a string a tool can return.

## 6. File layout

One package, one `pyproject.toml`, three processes (see the discussion of repos in the chat: one repository is a demo
choice, and the services only talk through contracts so they could be split later):

```
src/ai_chat_2026_12/
  ... existing code (config, clients, bootstrap, chat/, rag/, ui/) ...
  desk/
    agent.py             # builds the resolution agent (tools, MCP client, A2A client, hook)
    approval.py          # approval hook + audit log + pending-approval data types
    tools.py             # calculate_refund, check_fraud (A2A wrapper)
    policy/refund_policy.pdf   # demo policy for RAG
  services/
    orders_mcp/
      server.py          # MCPServer with get_order, issue_refund
      data.py            # mock orders
    fraud_a2a/
      server.py          # A2AServer around the fraud agent
      scoring.py         # deterministic risk scoring tool
  ui/
    desk_page.py         # chat + approval card + activity panel
scripts/
  run_demo.sh            # start MCP server, fraud agent, Streamlit
tests/
  test_calculate_refund.py
  test_approval.py       # hook behaviour with a fake event
  test_orders_mcp.py     # server tools directly and over HTTP
  test_fraud_scoring.py
docs/
  hackathon-support-desk-plan.md   # this file
```

`app.py` gets one more `st.Page` for the desk. Services never import each other or the UI.

## 7. Build order

Riskiest pieces first, each proven **in isolation** before wiring:

| Step | Work | Proof that it works | Estimate |
|---|---|---|---|
| 1 | **Orders MCP server** + mock data; test with a small client | `get_order` and `issue_refund` work over HTTP; idempotency test passes | 1.5 h |
| 2 | **Approval hook** on a trivial agent with one fake risky tool | Interrupt appears, approve/edit/reject each behave; resume works with the same agent object | 1.5 h |
| 3 | **Fraud agent over A2A**, called from a script | Agent card readable; a call returns a verdict | 2 h |
| 4 | **Resolution agent** wiring: MCP tools + A2A tool + `calculate_refund` | Terminal run of scenario 1 reaches the interrupt | 2 h |
| 5 | **Policy PDF + RAG tool** (index with existing `RagService`) | Policy questions return page citations | 1 h |
| 6 | **Streamlit desk page**: chat, approval card, activity panel | Browser run of both scenarios | 2.5 h |
| 7 | **Run script, tests, polish, demo rehearsal**, record a fallback video | A cold start runs the demo in 5 minutes | 2 h |
| | **Total** | | **about 12.5 h** |

**If time runs short, cut in this order:** the activity-panel polish, then the second (fraud-refusal) scenario, then
the A2A hop (replace it with a local agent-as-tool, and say so). Never cut HITL or MCP.

## 8. The 5-minute demo script

| Time | What happens | What to say |
|---|---|---|
| 0:00 | Show the Desk page. Type: *"Order 1042 arrived damaged, customer wants a refund."* | "One agent, three kinds of tools: knowledge, a tool server, and another agent." |
| 0:30 | The activity panel fills: policy search with page citation, `get_order` over MCP, fraud check over A2A | "Policy comes from RAG, the order from an MCP server, the risk from a separate agent over A2A." |
| 1:30 | Approval card appears with the exact refund arguments | "The agent is about to move money, so it has to ask." |
| 2:00 | Edit the amount and approve | "The human can edit, not just approve. The change flows into the tool call." |
| 2:30 | The agent issues the refund and replies with a policy citation | "The write happened only after the approval, and the log shows it." |
| 3:00 | **Scenario 2:** a suspicious order. The fraud agent flags high risk | "Same agent, different outcome: it refuses and escalates." |
| 3:45 | Show the audit log and the architecture slide (three processes, three protocols) | "Everything talks through MCP and A2A, so each piece could live in its own repo or team." |
| 4:30 | Close: what was tested (RAG, tools, MCP, A2A, HITL) and what production would add | See the demo-only vs production table in the chat discussion |

**Fallbacks:** a pre-recorded video, screenshots of the activity panel and approval card, and a seeded mock order set so
the run is identical every time.

## 9. Test plan

| Area | Test |
|---|---|
| `calculate_refund` | Rules from the policy (time window, damaged item, cap); edge values |
| Orders MCP server | Tool schemas; valid and invalid refund; **idempotent** second call; start the server and call it over HTTP |
| Fraud scoring | Deterministic outputs for the three mock orders |
| Approval hook | With a fake event: non-risky tools pass through; `issue_refund` raises an interrupt; approve, edit and reject paths; audit entries written |
| Resolution agent (integration, manual) | Both scenarios end to end in the terminal, then in the browser |
| Safety checks (stretch) | A prompt-injection string in an order note does not cause an unapproved refund; the card shows the real arguments |

Unit tests run without network. Integration runs need the three processes and the Azure endpoint.

## 10. Risks and mitigations

| Risk | Likelihood | Mitigation |
|---|---|---|
| Streamlit reruns break the pause/resume flow | Medium | Keep the agent and pending interrupts in `st.session_state`; render the card from state; prove the flow in step 2 and step 6 |
| MCP client lifecycle inside Streamlit (connections opened per rerun) | Medium | Create one client per session, hold it in session state, and test reconnect behaviour; fall back to a per-call context manager |
| A2A on Python 3.15 or with the Azure-backed model misbehaves | Medium | Prove it in step 3 before building on it; fallback is a local agent-as-tool |
| Model calls the wrong tool or skips a step | Medium | Clear tool descriptions and prompt; deterministic `calculate_refund`; the approval gate protects the one dangerous action regardless |
| Azure rate limits during the demo | Low-Medium | Warm up before presenting; short prompts; a pre-recorded fallback |
| Scope creep | High | Fixed build order and the cut list in section 7 |
| Dependency problems (Poetry cannot resolve Strands) | Known | Already handled with `pip` inside the Poetry environment; record added packages in `pyproject.toml` |

## 11. AgentCore: what is and is not in scope

- **Not used live.** There are no AWS credentials on this machine, and the agreed constraint is to use only what the
  existing `.env` supports.
- The `agentcore` CLI and the Strands, `boto3` and `mcp` packages are present locally, but nothing is deployed.
- **Designed to be AgentCore-ready later:** the fraud agent and the MCP server are self-contained services behind
  protocol boundaries, which is what AgentCore Runtime and Gateway host. Moving them would mean adding the AgentCore
  SDK entrypoint, a model provider the account can reach, and the deployment configuration. See
  [agentic-platform-on-aws.md](agentic-platform-on-aws.md).
- In the demo, AgentCore can be **mentioned** as the production hosting path (Runtime for the agents, Gateway and
  Policy for the tools, Identity for delegated access), without being claimed as running.

## 12. Open questions

1. **Model deployment for the fraud agent:** reuse the same chat deployment, or a smaller one if available?
2. **Presentation format:** live demo only, or live plus a short slide for the architecture?
3. **Team size and time available:** this plan assumes about 12.5 hours of work for one or two people.
4. **Any part you want removed or added** before building starts (for example the prompt-injection stretch test)?

## 13. Definition of done

- [ ] Both scenarios run end to end from a cold start using `scripts/run_demo.sh`
- [ ] RAG answer shows a policy page citation
- [ ] The MCP server and the A2A agent run as separate processes; the app talks to them only over the network
- [ ] The approval card shows the real tool arguments; approve, edit and reject all work; nothing is refunded without approval
- [ ] The audit log records every decision
- [ ] Unit tests pass (`pytest`) and lint is clean (`ruff check .`)
- [ ] The demo runs in under 5 minutes, rehearsed twice, with a fallback video
- [ ] `docs/architecture.md` and `docs/project-structure.md` updated for the new pieces
- [ ] One slide or diagram of the architecture
