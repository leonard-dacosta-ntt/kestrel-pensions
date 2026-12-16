# Pension assistant: tools, and where everything lives

A reference for the pension demo: every tool the assistant can call, what a "local tool" is, which file defines each
thing, and where to change what. It was written from the running system and the actual files.

Companion documents: [how the language model is used](pension-assistant-llm-usage.md), [requirements](pension-assistant-requirements.md) (what it must do),
[plan](pension-assistant-plan.md) (how it was built, status, how to run), [architecture](architecture.md).

## Contents

1. [The processes at a glance](#1-the-processes-at-a-glance)
2. [The assistant's tools](#2-the-assistants-tools)
3. [What a "local tool" is](#3-what-a-local-tool-is)
4. [Things that are not tools](#4-things-that-are-not-tools)
5. [The guard: rules that run before every tool](#5-the-guard-rules-that-run-before-every-tool)
6. [Folder map](#6-folder-map)
7. [Where is the state?](#7-where-is-the-state)
8. [Following one request through the files](#8-following-one-request-through-the-files)
9. [I want to change...: where to edit](#9-i-want-to-change-where-to-edit)
10. [Which test covers what](#10-which-test-covers-what)
11. [Other things in the repository](#11-other-things-in-the-repository)

---

## 1. The processes at a glance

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

Started by `scripts/run_demo.sh`. Four Python processes, no shared objects: they talk only over MCP, A2A and a few
HTTP routes.

## 2. The assistant's tools

The assistant sees **11 tools**: 6 local and 5 MCP. (The verification agent is reached through the local `assess_risk` tool.)

### 2.1 Local tools (6): run inside the app process

All six are defined in **`src/ai_chat_2026_12/pension/tools.py`**, inside `make_local_tools(ctx)`, and handed to the
agent in `pension/agent.py` (`build_assistant`).

| Tool | What it does | Backed by |
|---|---|---|
| `search_rules` | Searches the scheme-rules document and returns passages with page numbers (RAG) | `rag/service.py` `RagService.search_text` over the `PensionSchemeRules` collection (`pension/knowledge.py`) |
| `calculate_contribution` | Checks a payment against the limits; works out the amount added and the total | `pension/rules.py` `calculate_contribution`, fed with the member's year-to-date from the pension service |
| `validate_nomination` | Checks a proposed beneficiary list (shares, count, duplicates, under 18) | `pension/rules.py` `validate_nomination` |
| `assess_risk` | Asks the verification agent for a risk and vulnerability check (REQUIRED before any change) | **A2A call** to port 8003; facts are built from the pension service, not by the model |
| `create_case` | Hands a request to a colleague; an under-18 case needs the complete proposal | `pension/audit.py` `CaseQueue` |
| `list_my_requests` | Shows the member the status of their cases | `pension/audit.py` `CaseQueue.for_member` |

### 2.2 MCP tools (5): live in separate services

| Tool | Service (port) | Defined in | Implemented by | What it does |
|---|---|---|---|---|
| `get_pension_overview` | Pension (8001) | `services/pension_mcp/server.py` | `services/pension_mcp/service.py` `get_overview` | Pot, yearly total, linked accounts, flags |
| `get_nominations` | Pension (8001) | same | `get_nominations` | Current beneficiaries |
| `update_nominations` | Pension (8001) | same | `update_nominations` | Replaces the whole list (validated server-side; refuses under-18) |
| `create_payment` | Payments (8002) | `services/payments_mcp/server.py` | `services/payments_mcp/service.py` `create_payment` | Starts a payment awaiting the member's bank authorisation |
| `get_payment_status` | Payments (8002) | same | `get_payment_status` | `awaiting_authorisation`, `completed` or `failed` plus reason |

The assistant discovers these at start-up (`pension/agent.py` calls `list_tools_sync()` on both clients), so adding an MCP
tool to a server makes it appear without changing the assistant's tool list.

### 2.3 The verification agent (A2A)

| Item | Where |
|---|---|
| The agent and its single advertised skill `assess_change_risk` (defined explicitly in `build_skill()`) | `services/verification_a2a/server.py` |
| The scoring logic (deterministic); the internal tool behind the skill is `score_change_risk` | `pension/rules.py`, and the `@tool` wrapper in `services/verification_a2a/server.py` |
| The agent card (name, description, version `1.0.0`, skill with tags and an example) | served at `http://127.0.0.1:8003/.well-known/agent-card.json`; built in `build_server()` |
| The A2A client call | `pension/agent.py` `_default_verifier`, used by `assess_risk` |

### 2.4 The other RAG page has its own tools

The **Agentic RAG** page (a separate feature, not the pension assistant) has two different tools, `search_document` and
`search_web`, defined in `src/ai_chat_2026_12/rag/agent.py`. They are not part of the pension assistant.

## 3. What a "local tool" is

A local tool is a function that lives **in the same program as the assistant**. The assistant decides to call it, but
calling it is an ordinary function call: nothing goes over the network to a separate service.

| | Local tool | MCP tool |
|---|---|---|
| Where it runs | In the app process | In a separate service process |
| How it is called | Direct function call | Over the network using MCP |
| Who else can use it | Only this assistant | Any MCP client (another agent, an IDE, a chat app) |
| Good for | Logic that belongs to this assistant: calculations, validation, search, handing over a case | Shared systems of record: member data, payments |
| If it breaks | The assistant breaks with it | Only that service is affected |

Rule of thumb used here: money and member records sit behind MCP services; maths and checks are local, deterministic code.
In code a local tool is a function with Strands' `@tool` decorator; its name, docstring and parameter descriptions are
what the model sees, so they are written as instructions.

## 4. Things that are not tools

These exist on purpose **outside** the assistant's reach. `tests/test_import_boundary.py` checks that the payments
server exposes exactly two agent tools, and `tests/test_services_http.py` checks both servers' tool lists.

| Thing | Where | Who uses it | Why it is not a tool |
|---|---|---|---|
| Bank decision (`POST /bank/{session}/decision`) and bank page data (`GET /bank/{session}`) | `services/payments_mcp/server.py` | The mock bank panel in the UI (`ui/cards.py`, `ui/pension_page.py`) | Only the member can authorise a payment |
| Credit a pension (`POST /internal/contribution-completed`) | `services/pension_mcp/server.py` | The payments service, when a payment completes | The assistant must not be able to credit money |
| Annual allowance (`GET /internal/allowance/{member}`) | same | The payments service | Used to enforce the yearly limit server-side |
| Apply a colleague-approved nomination (`POST /internal/apply-reviewed-nominations`) and read nominations for review (`GET /internal/nominations/{member}`) | same | The Case queue page (`ui/colleague_page.py`) | Only a colleague can approve a beneficiary under 18 |
| `POST /internal/reset`, `GET /health` | both servers | The Reset button, the run script, status dots | Demo and operations only |

**Why the bank decision is not a tool.** The assistant can start a payment but has no way to finish one. Completing it
is a different actor's job, and a missing tool is the strongest guarantee, because there is nothing for a model to be
tricked into calling.

```mermaid
sequenceDiagram
    autonumber
    participant A as Assistant (two payment tools only)
    participant Y as Payments service
    actor Mem as Member
    participant PS as Pension service

    A->>Y: create_payment(request_key)
    Y-->>A: status awaiting_bank
    A->>Y: create_payment(same request_key)
    Y-->>A: the same payment, no second one
    Note over A,Y: There is no complete_payment tool.<br/>The model cannot finish a payment, however it is asked.
    Mem->>Y: bank route: approve or decline (outside the agent)
    alt approved
        Y->>Y: status completed
        Y->>PS: contribution completed (internal route)
        PS->>PS: credit the pot, once only
    else declined or left waiting
        Y->>Y: status failed or expired
        Note over PS: nothing is credited
    end
    A->>Y: get_payment_status
    Y-->>A: the real outcome (a failed notification is retried here)
```

## 5. The guard: rules that run before every tool

**`src/ai_chat_2026_12/pension/approval.py`**, class `PensionGuard`, registered in `pension/agent.py`. It is a Strands hook
(a function that runs before and after each tool call), so it applies whatever the model decides.

Before a tool runs it:

1. **Forces the signed-in member's ID** into any `member_id` argument: the model cannot read another member's data.
2. For `create_payment` and `update_nominations`: **refuses unless a matching verification exists and does not say
   "escalate"**, re-validates the amount or nominations with `pension/rules.py`, then **pauses for the member's
   confirmation** (a Strands interrupt). Only an explicit confirm or edit lets it run; anything else cancels it.
3. Sets the payment's **request key** itself (so a retry never pays twice).

After a tool runs it records the **activity trail** and the **audit log** (`pension/audit.py`), keeps the pending bank
step, and tells the model when the member edited the amount.

The confirmation cards that the member sees are rendered by `ui/cards.py` from the interrupt's data (the real tool
arguments), and answered in `ui/pension_page.py`.

How the pause and the resume work, step by step. The reply text is deliberately empty while a confirmation is pending,
because Strands turns the result into the list of pending confirmations, which the member must never see.

```mermaid
sequenceDiagram
    autonumber
    actor Mem as Member
    participant P as Page (pension_page.py)
    participant S as Strands agent
    participant G as PensionGuard

    P->>S: agent(message)
    S->>G: before(create_payment)
    G->>G: verification, amount and limits rechecked in code
    G->>S: event.interrupt("confirm_payment", reason=card data)
    S-->>P: AgentResult, stop_reason = "interrupt", interrupts = [...]
    Note over P: Saves the interrupts as PENDING,<br/>draws the card, disables the chat box.<br/>The reply text is empty on purpose.
    P-->>Mem: Confirm your payment (card)
    Mem->>P: Confirm, Edit amount or Cancel
    P->>S: agent([ {interruptResponse: {interruptId, response}} ])
    S->>G: before(create_payment) runs again
    G->>G: event.interrupt now returns the member's answer
    alt confirm, or edit with a valid amount
        G-->>S: continue (amount replaced if edited)
        Note over S: the payment tool runs
    else cancel, invalid edit, or anything else
        G-->>S: cancel_tool = "member cancelled, no money moved"
        Note over S: the model is told, and explains kindly
    end
    S-->>P: AgentResult with the reply text
```

## 6. Folder map

```
ai_chat_2026_12/
├── app.py                      Entry point: page setup, navigation (My pension, Case queue, Chat, Agentic RAG)
├── pyproject.toml              Dependencies, pytest and ruff settings
├── .env / .env.example         Azure OpenAI settings (the real file is git-ignored)
├── README.md                   Overview and how to run
├── docs/                       All documentation (see docs/README.md for the index)
├── scripts/
│   ├── run_demo.sh             Starts the 3 services and the app; --reset restores demo data
│   ├── make_scheme_pdf.py      Generates the fictional rules PDF
│   ├── index_scheme_rules.py   Loads the PDF into the vector database (--force rebuild, --show inspect)
│   ├── run_scenarios.py        Live runs of scenarios S1 to S5 (also the shared helper for the other scripts)
│   ├── run_edge_scenarios.py   Live edge cases (limits, validation, injection, other members' data...)
│   ├── run_approval_scenario.py  Live under-18 flow including the colleague's approval
│   ├── run_demo_prompts.py     Runs the two beneficiary demo prompts exactly as shown in the app
│   ├── run_ui_scenario.py      Drives the real page headlessly and clicks every card
│   └── measure_model_usage.py  Measures model calls, tokens and tool calls for one scenario
├── src/ai_chat_2026_12/
│   ├── config.py               The only reader of environment variables; timeouts and limits
│   ├── clients.py              OpenAI and vector-database client factories
│   ├── bootstrap.py            Wires the RAG service together (get_rag takes a collection name)
│   ├── chat/                   Plain chatbot (chat/service.py)
│   ├── rag/                    Generic RAG building blocks and the separate Agentic RAG page's agent
│   │   ├── chunking.py         PDF to chunks (sentence-aware, with overlap)
│   │   ├── embeddings.py       Text to vectors
│   │   ├── vectorstore.py      The only code that talks to the vector database
│   │   ├── service.py          RagService: index a PDF, search, inspect
│   │   ├── models.py, prompts.py, classic.py, agent.py   Types, prompts, classic RAG, Agentic RAG agent
│   ├── pension/                THE ASSISTANT (runs inside the app process)
│   │   ├── rules.py            ALL business rules and scoring (single source of truth, pure code)
│   │   ├── mock_data.py        The five fictional members (relative dates)
│   │   ├── agent.py            Builds the assistant, connects MCP and A2A, holds the system prompt
│   │   ├── tools.py            The 6 local tools
│   │   ├── approval.py         The guard hook (identity, verification gate, confirmations, audit)
│   │   ├── context.py          Per-conversation state and access to the services
│   │   ├── audit.py            Audit log, activity trail, and the colleague case queue
│   │   ├── knowledge.py        The rules PDF as a vector collection (PensionSchemeRules)
│   │   ├── models.py           The language model (Azure OpenAI) used by agents
│   │   └── scheme_rules.pdf    The fictional rules document (generated)
│   ├── services/               SEPARATE PROCESSES: never import each other or the UI
│   │   ├── pension_mcp/        server.py (MCP tools + internal routes), service.py (logic)
│   │   ├── payments_mcp/       server.py (MCP tools + bank simulation), service.py (payment state machine)
│   │   └── verification_a2a/   server.py (A2A agent + deterministic scoring tool)
│   └── ui/
│       ├── pension_page.py     My pension page: assistant, cards, bank panel, activity, audit, demo prompts
│       ├── colleague_page.py   Case queue: acknowledge, approve and apply, reject, resolve
│       ├── cards.py            Confirmation cards and the mock bank panel (native, from real arguments)
│       ├── pension_state.py    Case queue / audit / activity shared across browser sessions
│       ├── menu.py             The sidebar menu, with a live badge of unread cases on "Case queue"
│       ├── theme.py, components.py   Styling, page width, shared chat widgets and the plain-language failure message
│       └── chat_page.py, rag_page.py   The two original pages
└── tests/                      Automated tests (see section 10; run `poetry run pytest` for the count)
```

Runtime folders that are created while running and git-ignored: `.run/` (logs), `.weaviate_data/` (the vector
database's files).

## 7. Where is the state?

| State | Lives in | Survives |
|---|---|---|
| Member balances, nominations | `services/pension_mcp/service.py`, in the service's memory | Browser refresh and app restart; **lost if the pension service restarts** |
| Payments and their states | `services/payments_mcp/service.py`, in memory | Same |
| Case queue, audit log, activity trail | `ui/pension_state.py` (a cache shared by every browser session of the app) | Browser refresh and other browsers; lost when the **app** restarts |
| Each member's conversation, the assistant's memory, a waiting confirmation card | `ui/pension_page.py` `_store()` (process-wide store) | Refresh and switching member; lost when the app restarts, "Clear conversation" or a failure recovery |
| The rules, as searchable chunks | Embedded vector database: files in `.weaviate_data/`, collection `PensionSchemeRules` | Everything, including restarts (rebuild with `scripts/index_scheme_rules.py --force`) |
| Settings and secrets | `.env` | n/a |
| Logs | `.run/*.log` | Until deleted |

## 8. Following one request through the files

"Pay in £3,000 and add my spouse as a beneficiary":

1. **`ui/pension_page.py`** takes the typed message and calls the assistant (`_run`).
2. **`pension/agent.py`**: the Strands assistant reads its system prompt and calls tools.
3. `search_rules` (**`pension/tools.py`** → `rag/service.py` → vector database) finds the rules, with page numbers.
4. `get_pension_overview`, `get_nominations` (**MCP** → `services/pension_mcp/`), made safe by **`pension/approval.py`**
   (member ID forced).
5. `calculate_contribution` and `validate_nomination` (**`pension/rules.py`**) work out the amounts and checks.
6. `assess_risk` (**`pension/tools.py`** → **A2A** → `services/verification_a2a/server.py` → `pension/rules.py` scoring).
7. `create_payment`: the guard (**`approval.py`**) checks verification and limits, then **pauses**. **`ui/cards.py`**
   draws the payment card; **`ui/pension_page.py`** sends the member's answer back.
8. The payments service (**`services/payments_mcp/`**) creates the payment; the **bank panel** (`ui/cards.py`) sends the
   member's decision to its bank route; on "authorise" the payments service notifies the pension service, which credits
   the pot (`services/pension_mcp/service.py` `contribution_completed`).
9. `get_payment_status`, then `update_nominations` (another confirmation card), then the audit log
   (**`pension/audit.py`**) holds every step.

## 9. I want to change...: where to edit

| I want to change | Edit | Then |
|---|---|---|
| A limit, the relief rate, a risk weight | `pension/rules.py` (and the matching sentence in `scripts/make_scheme_pdf.py`) | `scripts/make_scheme_pdf.py`, then `scripts/index_scheme_rules.py --force`; restart services that import it |
| What the policy document says | `scripts/make_scheme_pdf.py` | Same two commands. Changing only the PDF changes what the assistant *says*, not what the system *allows* |
| What the assistant says or how it behaves | `SYSTEM_PROMPT` in `pension/agent.py` | Restart the app |
| Add a local tool | A new `@tool` function inside `make_local_tools` in `pension/tools.py`; add its name to `SOURCES` in `pension/approval.py` | Add a test in `tests/test_pension_tools.py` |
| Add an MCP tool | A function with `@server.tool(description=...)` in the right `services/*/server.py`, logic in its `service.py` | Restart that service; the assistant discovers it |
| Add a confirmation step for a tool | Add its name to the gate in `pension/approval.py` (`before`) and a card in `ui/cards.py` | Tests in `tests/test_approval.py` |
| Add a member or change demo data | `pension/mock_data.py` | Restart the pension and payments services (or Reset demo data) |
| Add a demo prompt | `DEMO_PROMPTS` in `ui/pension_page.py` | Restart the app |
| Page layout or styling | `ui/pension_page.py`, `ui/theme.py` | Restart the app |
| Timeouts, retries, model | `config.py`, `.env` | Restart the app and the verification agent |
| Add a service | A new folder under `services/` with `server.py` and `service.py`; start it in `scripts/run_demo.sh` | Never import it from the app (the boundary test enforces this) |

**After any code change, restart the process that runs it.** A long-running app can keep an old version of a module; this
caused the "get_rag() takes 0 positional arguments" error.

## 10. Which test covers what

| Test file | Covers |
|---|---|
| `test_pension_rules.py` | Limits, relief, nomination rules, risk scoring and boundaries |
| `test_pension_service.py` | Pension service logic, colleague-approved nominations, conflicts |
| `test_payments_service.py` | Payment states, only the bank completes, idempotency, expiry, notification |
| `test_verification_tool.py` | The verification agent's deterministic tool |
| `test_approval.py` | The guard: member override, every refusal, confirm/edit/cancel, audit |
| `test_pension_tools.py` | The local tools, including unusable or unreachable verification and case rules |
| `test_cases.py` | The case queue: supersede, decisions, the requester can never act |
| `test_scheme_pdf.py` | The PDF text agrees with the code's numbers; page numbers |
| `test_import_boundary.py` | No cross-imports; the internal routes are not tools; `get_rag` signature |
| `test_neutrality.py` | No real company or vendor names anywhere in the project |
| `test_services_http.py` | The running services over real MCP and HTTP (skipped if they are down) |
| `test_pension_ui.py` | The pages headlessly: cards, bank panel, colleague actions, shared queue, refresh, errors |
| `test_error_handling.py` | Malformed requests get a 400, failures are logged, pages explain a failed model call |
| `test_menu.py` | What counts as unread, how the badge is drawn, that the menu follows new cases |
| `test_docs.py` | The docs index, the paths named in documents, the structure map and the versions table stay accurate |
| `pension_fakes.py` | Test helpers (fake clients, fake assistant, fake events) |
| `test_chunking.py`, `test_config.py`, `test_rag_service.py` | The generic building blocks |

Live runs against the real model (not part of `pytest`): the `scripts/run_*` files.

## 11. Other things in the repository

- **Removed:** the old `docker-compose.yml` (a Weaviate container the project no longer uses; the vector database is embedded).
- **The Chat and Agentic RAG pages** (`ui/chat_page.py`, `ui/rag_page.py`, `chat/`, `rag/`) predate the pension demo.
  The pension assistant reuses the RAG building blocks but has its own collection.
- **Refund-desk documents** (`docs/hackathon-support-desk-*.md`): the earlier, unused alternative scenario.
