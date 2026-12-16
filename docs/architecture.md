# Architecture

How the application is put together, and why. Read this before the code. For a guided order of study see
[study-guide.md](study-guide.md); for where every file lives see [project-structure.md](project-structure.md).

## What the application is

A Streamlit web application with four pages, built to show what an **agentic application** looks like when it is built
carefully:

| Page | What it is |
|---|---|
| **My pension** (the main one) | A fictional pension assistant ("Kestrel Pensions"). The member pays in a one-off contribution and changes beneficiaries by talking to it. It combines a language model, retrieval from a vector database (RAG), tools, MCP, a second agent (A2A) and human confirmation |
| **Case queue** | What a colleague sees: requests the assistant handed over because a person must decide. Shows a live badge of unread cases on the menu |
| **Chat** | A plain chatbot on the same model |
| **Agentic RAG** | Upload a PDF and ask questions. The answer is grounded in the PDF with page citations, and falls back to a web search only when the PDF has nothing relevant |

At run time it is **four programs**: the Streamlit app (which hosts the assistant, its guard, its local tools and the
vector database client), two tool servers (pension and payments, both MCP, with no AI inside) and a verification agent
(A2A). All data is fictional.

## Design goals

1. **The model reads and talks. Code decides. People authorise.** Amounts, limits, risk scores, identity and
   confirmation come from tested code, never from the model. The assistant has no tool that can authorise a payment or
   credit a pension.
2. **No repetition.** Configuration, client creation, prompts, business rules and UI pieces each exist in exactly one
   place (`config.py`, `clients.py`, `rag/prompts.py`, `pension/rules.py`, `ui/components.py`).
3. **Business logic is testable.** Nothing important runs only inside a Streamlit page. Services are classes that take
   their dependencies in the constructor, so tests pass fakes.
4. **Replaceable infrastructure.** The vector database, the embedding model and the language model sit behind small
   classes, so swapping one touches one file.
5. **Contracts between programs.** The programs talk only over MCP, A2A or plain HTTP, and never import each other's
   code, so each can be replaced or deployed on its own.
6. **Thin UI.** Pages translate between widgets and services. They contain no retrieval, rule or prompt logic.

## The system at a glance: programs and protocols

The hackathon demo is a second shape on top of the original app: one Streamlit process hosting the assistant, and three
separate programs reached only over network contracts.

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

Guarantees, each with a test: the guard hook (`pension/approval.py`) forces the signed-in member's ID, refuses any change
without a matching, non-escalated verification, and pauses for the member's explicit confirmation; the payments state
machine lets only the bank route complete a payment; the pension service credits a payment only when the payments service
notifies it; and no process imports another's code. Details: [pension-assistant-plan.md](pension-assistant-plan.md) and
[pension-assistant-requirements.md](pension-assistant-requirements.md).

## The layers

The same system, drawn by **responsibility** instead of by process. Read it from the top: a request travels
down through the layers, and each layer may only use the one below it.

```mermaid
flowchart TB
    subgraph L1["LAYER 1 · INTERFACE · Streamlit, the only code that imports streamlit"]
        UI["🖥️ Pages and cards<br/>pension_page · colleague_page · cards · menu"]
    end
    subgraph L2["LAYER 2 · AGENT · one Strands agent per signed-in member"]
        AG["🤖 Pension assistant<br/>system prompt + model + tools"]
    end
    subgraph L3["LAYER 3 · CONTROL · runs around EVERY tool call, in code, not in the prompt"]
        GD["🛡️ PensionGuard<br/>identity · verification gate · confirmation pause · audit"]
    end
    subgraph L4["LAYER 4 · CAPABILITIES · what the agent can do"]
        LT["🧰 Local tools ×6<br/>in-process"]
        MC["🔌 MCP clients<br/>pension · payments"]
        AC["🤝 A2A client<br/>assess_risk"]
    end
    subgraph L5["LAYER 5 · DOMAIN RULES · pure functions, no network, no model"]
        RU["📏 rules.py<br/>limits · top-up · beneficiary rules · risk scoring"]
    end
    subgraph L6["LAYER 6 · SERVICES · separate processes, contracts only"]
        PS["Pension service :8001"]
        YS["Payments service :8002<br/>+ bank simulation routes"]
        VS["Verification agent :8003"]
    end
    subgraph L7["LAYER 7 · DATA AND MODEL"]
        VDB[("📄 Vector database<br/>rules PDF")]
        MEM[("🗄️ Service state<br/>in memory, resets")]
        LLM["☁️ Azure OpenAI<br/>chat + embeddings"]
    end

    UI --> AG
    AG --> GD
    GD --> LT
    GD --> MC
    GD --> AC
    LT --> RU
    LT --> VDB
    MC --> PS
    MC --> YS
    AC --> VS
    PS --> RU
    VS --> RU
    PS --> MEM
    YS --> MEM
    AG --> LLM
    VS --> LLM

    classDef iface fill:#EEF2FF,stroke:#6366F1,stroke-width:2px,color:#14213D
    classDef agent fill:#FCEBD3,stroke:#B45309,stroke-width:3px,color:#14213D
    classDef control fill:#FDE2E2,stroke:#B91C1C,stroke-width:3px,color:#14213D
    classDef cap fill:#D5EDE9,stroke:#0F766E,stroke-width:2px,color:#14213D
    classDef rule fill:#FEF9C3,stroke:#A16207,stroke-width:2px,color:#14213D
    classDef svc fill:#FFFFFF,stroke:#6B7280,stroke-width:2px,color:#14213D
    class UI iface
    class AG,VS agent
    class GD control
    class LT,MC,AC cap
    class RU rule
    class PS,YS,VDB,MEM,LLM svc
```

| Layer | Question it answers | Why it is separate |
|---|---|---|
| 1 Interface | What does the person see and click? | Only this layer knows about Streamlit, so everything below it can be tested without a browser |
| 2 Agent | What should happen next? | The only layer that reasons. It is the least trusted, so it sits above the control layer |
| 3 Control | Is this allowed, and does the person agree? | Rules are enforced here in code, because a prompt can be argued with |
| 4 Capabilities | What can the agent actually do? | Local tools, MCP tools and another agent all look the same to the model, but live in different places |
| 5 Domain rules | What are the numbers and limits? | Pure functions with no network and no model, shared by the services and the tools, so there is one source of truth |
| 6 Services | Who owns the data and the workflow? | Separate programs that other parts can only reach through a contract (MCP, A2A or HTTP) |
| 7 Data and model | Where is knowledge and reasoning kept? | Replaceable: another vector database or another model changes one file |

### Defence in depth: what stands between a request and an action

Five independent checks, and only the first is the language model. The point of the design is that **the later checks
do not depend on the earlier one being right**, so a model that is fooled still cannot move money.

```mermaid
flowchart LR
    REQ(["💬 Request<br/>from the member,<br/>or hidden in text"]) --> L1
    L1{"1 · PROMPT<br/>asks the model<br/>to behave"} --> L2
    L2{"2 · GUARD<br/>identity forced<br/>verification required<br/>amounts rechecked"} --> L3
    L3{"3 · MEMBER<br/>sees a card built from<br/>the real arguments"} --> L4
    L4{"4 · SERVICE<br/>validates again with<br/>the same rules"} --> L5
    L5{"5 · BANK<br/>the member authorises,<br/>no tool can"} --> DONE(["✅ Money moves<br/>or change applies"])

    L1 -. "can be talked out of it" .-> X1["⚠️ not relied on"]
    L2 -- "blocked" --> STOP(["⛔ Nothing happens<br/>activity and audit record why"])
    L3 -- "cancel" --> STOP
    L4 -- "invalid" --> STOP
    L5 -- "declined or expired" --> STOP
    L2 -- "needs a person" --> CASE(["🧑‍💼 Case for a colleague"])

    classDef weak fill:#FEF9C3,stroke:#A16207,stroke-width:2px,color:#14213D
    classDef strong fill:#D5EDE9,stroke:#0F766E,stroke-width:3px,color:#14213D
    classDef stop fill:#FDE2E2,stroke:#B91C1C,stroke-width:2px,color:#14213D
    classDef end1 fill:#EEF2FF,stroke:#6366F1,stroke-width:2px,color:#14213D
    class L1,X1 weak
    class L2,L3,L4,L5 strong
    class STOP,CASE stop
    class REQ,DONE end1
```

### The dependency rule

Dependencies point **downwards only**:

```
ui  ->  pension / chat / rag  ->  clients, config          services/ (separate programs) -> pension/rules.py only
```

- `ui/` and `app.py` may import the assistant and the services' clients. Nothing outside them imports `streamlit`.
- The programs under `services/` import only the pure `pension/rules.py` and `pension/mock_data.py`. They never import
  each other, the assistant or the interface. `tests/test_import_boundary.py` enforces this.
- Classes receive their collaborators through constructors. They do not create clients themselves.
- Only `config.py` reads environment variables. Only `clients.py` constructs SDK clients. Only `bootstrap.py` wires the
  retrieval objects together, and only `pension/agent.py` wires the assistant together.

If you find yourself importing `streamlit` outside `ui/` and `app.py`, the code is in the wrong layer.

## Key components

### Foundation (shared by every page)

| Component | Responsibility |
|---|---|
| `config.Settings` | Immutable settings read once from the environment. Normalises the Azure endpoint. Fails with a clear `ConfigError` listing every missing variable. Also holds the timeouts and retries for model calls. |
| `clients` | `get_openai_client()` and `get_weaviate_client()`: created once, cached. The vector-database factory reuses an already-running instance before starting an embedded one. |
| `bootstrap.get_rag(collection)` | The **composition root** for retrieval: builds `Embedder` + `VectorStore` for a named collection and hands them to `RagService`. The pension assistant and the RAG page use different collections. |

### The pension assistant (`pension/`)

| Component | Responsibility |
|---|---|
| `rules` | **All** business rules, limits and risk scoring, as pure functions and named constants. The single source of truth. |
| `mock_data` | Five fictional members, each built to trigger one situation. Dates are relative, so the demo behaves the same every day. |
| `agent` | Builds the assistant: the model, the local tools, the MCP tools, the guard as a hook, and the system prompt. Also creates the connections to the services. |
| `tools` | The six local tools (search the rules, calculate a contribution, validate a nomination, assess risk over A2A, create a case, list the member's requests). |
| `approval.PensionGuard` | The safety layer: forces the member's identity, requires a verification, pauses for the member's confirmation, and records the audit trail. |
| `context.AssistantContext` | Everything one conversation needs: who the member is, the service connections, the verification result, the logs. |
| `audit` | The audit log, the activity trail and the colleague case queue. |
| `knowledge` | The scheme-rules PDF, indexed into its own vector collection. |

### The separate programs (`services/`)

| Program | Port | What it is |
|---|---|---|
| `pension_mcp` | 8001 | MCP server with 3 tools (overview, nominations, update nominations) plus internal routes. No AI. |
| `payments_mcp` | 8002 | MCP server with 2 tools (create payment, payment status) plus the bank-simulation routes. No AI. |
| `verification_a2a` | 8003 | A Strands agent served over A2A with one scoring tool and a public agent card. Has a model. |

Each tool server has two layers: `server.py` (MCP and HTTP) and `service.py` (the logic, with no network code).

### Retrieval building blocks (`rag/`) and chat

| Component | Responsibility |
|---|---|
| `rag.service.RagService` | **Facade** used by everything else: `index_pdf`, `search`, `search_text`, `count`, `sample`. |
| `rag.chunking` | Pure functions: PDF bytes to `Chunk`s. No network. |
| `rag.embeddings.Embedder` | Text to vectors, in batches. |
| `rag.vectorstore.VectorStore` | The **only** module that knows Weaviate's API. |
| `rag.classic` / `rag.agent` | Classic RAG (one retrieval, one model call) and Agentic RAG (an agent with `search_document` and `search_web`). |
| `rag.prompts` | Every prompt string for the RAG page. The assistant's prompt lives with the assistant, in `pension/agent.py`. |
| `chat.service` | Streams a chat reply. |

### Interface (`ui/`)

Widgets and `st.session_state` only. `pension_page`, `colleague_page`, `cards`, `chat_page`, `rag_page`, plus
`pension_state` (shared state), `menu` (the live badge), `components` and `theme`.

## Technology by component

What each program and each part of the assistant is actually built with. "Model" means it makes calls to the language
model.

| Component | Role | Built with | Web server and protocol | Model? | Key libraries |
|---|---|---|---|---|---|
| **Streamlit app** :8501 | Interface, and host of the assistant | Streamlit | Starlette served by Uvicorn (the default `streamlit run` server in 1.68), WebSocket to the browser | Yes (the assistant) | `streamlit`, `openai`, `weaviate-client`, `pypdf` |
| **Pension assistant** (inside the app) | **Agent** | Strands `Agent` with `OpenAIResponsesModel` (`pension/models.py`) | None. A function call from the page | **Yes** | `strands-agents`, `mcp` (client), `a2a-sdk` (client) |
| **Local tools** (6, inside the app) | Neither: plain functions | Python functions decorated with `@tool` (`pension/tools.py`) | None. No server, no network of their own | No | `strands-agents`, `weaviate-client` (via `RagService`) |
| **Guard** (inside the app) | Neither: a hook | A Strands hook on `BeforeToolCallEvent` and `AfterToolCallEvent` (`pension/approval.py`) | None | No | `strands-agents` |
| **Pension service** :8001 | **MCP server** | `mcp.server.mcpserver.MCPServer` (`services/pension_mcp/`) | Starlette served by Uvicorn, MCP over **streamable HTTP** at `/mcp`, plus plain routes | **No** | `mcp`, `starlette`, `uvicorn` |
| **Payments service** :8002 | **MCP server** (and the bank simulation) | The same | The same, plus the bank routes | **No** | the same |
| **Verification agent** :8003 | **Agent**, served over A2A | Strands `Agent` with the same `OpenAIResponsesModel`, served by Strands `A2AServer` (`services/verification_a2a/`) | Starlette served by Uvicorn (`serve()` defaults to Starlette), A2A with the agent card at `/.well-known/agent-card.json` | **Yes**, but only to call its one scoring tool | `strands-agents`, `a2a-sdk` |
| **Scoring tool** (inside the verification agent) | Neither: a function | `@tool` calling `pension/rules.py` | None | No | none |
| **Vector database** | Data store | Weaviate, **embedded** in the app process (files in `.weaviate_data/`) | gRPC and HTTP on local ports, or an already-running instance | No | `weaviate-client` |
| **Embeddings and chat** | Language model service | Azure OpenAI through the `openai` client (`/openai/v1/`) | HTTPS | It is the model | `openai` |

Things worth knowing:

- **Two agents, two tool servers.** Only the assistant and the verification agent contain a model. The MCP servers are
  ordinary services that happen to speak MCP.
- **Starlette, not FastAPI.** Nothing in the project uses FastAPI. It is installed only because the `strands-agents[a2a]`
  extra brings it in, and Strands offers it as an option (`serve(app_type="fastapi")`), which we do not use. Our own
  code uses only `starlette.requests.Request` and `starlette.responses.JSONResponse` in the plain web routes.
- **Same model, three ways.** The agents use Strands' `OpenAIResponsesModel`. The plain Chat page and Classic RAG call
  the `openai` client's Responses API directly. Embeddings call `embeddings.create`.
- **Web routes that are not tools** (`/bank/...`, `/internal/...`, `/health`) are added with `custom_route`. They share the server
  with the MCP tools but are invisible to the assistant.
- **Why `@tool` and MCP look the same to the model.** Both give a name, a description and parameters. The difference is
  where the code runs: in the app process, or in another program found over the network.

Tested versions (a test compares this table with the installed packages, so it cannot go stale):

<!-- versions -->
| Package | Version |
|---|---|
| `streamlit` | 1.68.0 |
| `openai` | 2.54.0 |
| `strands-agents` | 1.69.0 |
| `mcp` | 2.3.0 |
| `a2a-sdk` | 0.3.26 |
| `starlette` | 1.10.0 |
| `uvicorn` | 0.57.0 |
| `weaviate-client` | 4.25.1 |
| `pypdf` | 7.4.0 |
| `fpdf2` | 2.9.0 |
| `ddgs` | 9.16.1 |
<!-- /versions -->

## How requests flow

The sequences below are the most direct way to see how the pieces cooperate. Read the first one end to end.

### Sequence: paying in £3,000

One request from the member's message to the closing reply. Read the numbers in order. Calls to the model happen
inside the "Assistant and model" box, between the steps shown. The member confirms at one point and the bank
authorises at another: those are two different people-controlled steps, and the assistant has no tool for either.

```mermaid
sequenceDiagram
    autonumber
    actor Mem as Member
    participant UI as Page
    participant A as Assistant and model
    participant G as Guard
    participant T as Local tools and vector DB
    participant V as Verification agent (A2A)
    participant PS as Pension service (MCP)
    participant Y as Payments service (MCP + bank routes)

    Mem->>UI: "Pay in £3,000 from my current account"
    UI->>A: message
    A->>T: search_rules (embeds the question, finds passages)
    A->>PS: get_pension_overview
    A->>T: calculate_contribution (code computes £750 added, £3,750 total)
    A->>T: assess_risk
    T->>V: A2A message with facts built from real data
    V-->>T: score, level, factors, action (from fixed rules)
    A->>G: create_payment(account, amount)
    G->>PS: overview again (recheck limits)
    G-->>UI: pause: confirm_payment
    UI-->>Mem: card built from the real arguments
    Mem->>UI: Confirm
    UI->>A: resume with the answer
    G->>Y: create_payment (request_key makes it once only)
    Y-->>A: awaiting_bank + bank session
    UI-->>Mem: mock bank panel
    Mem->>Y: Authorise (bank route, not a tool)
    Y->>PS: contribution completed (internal route, once only)
    A->>Y: get_payment_status
    Y-->>A: completed
    A-->>UI: summary with a rules citation
    UI-->>Mem: reply, pot updated, activity trail shown
```

The pause at step 10 is explained in [pension-assistant-tools-and-code-map.md](pension-assistant-tools-and-code-map.md)
(section 5). How many model calls this takes, measured, is in [pension-assistant-llm-usage.md](pension-assistant-llm-usage.md).

### Sequence: changing beneficiaries, including a beneficiary under 18

The two outcomes share the start. An adult change is confirmed by the member and applied. A change that involves
someone under 18 is **never** applied by the assistant: it becomes a case, a colleague (never the requester) reviews it,
and the pension service checks the list has not changed since before applying.

```mermaid
sequenceDiagram
    autonumber
    actor Mem as Member
    participant UI as Page
    participant A as Assistant and model
    participant G as Guard
    participant PS as Pension service (MCP)
    participant Q as Case queue (shared)
    actor Col as Colleague

    Mem->>UI: "Add Taylor, my spouse, 60%"
    UI->>A: message
    A->>A: validate_nomination (rules.py checks shares and ages)
    alt every beneficiary is an adult
        A->>G: update_nominations
        G-->>UI: pause with a card showing before and after
        Mem->>UI: Confirm on the card
        G->>PS: update_nominations (the service validates again)
        PS-->>A: applied
        A-->>Mem: confirmation, noting it is an expression of wish
    else a beneficiary is under 18
        A->>G: update_nominations (if the model tries)
        G-->>A: refused, a colleague must review
        A->>Q: create_case (minor_beneficiary, full proposal)
        A-->>Mem: kind explanation, nothing changed yet
        Note over Q: Menu badge on Case queue goes up
        Col->>Q: acknowledge (stays open, badge goes down)
        Col->>PS: approve and apply (internal route)
        PS->>PS: conflict check, list changed since?
        PS-->>Q: applied, case approved
        Mem->>UI: Your requests shows "Approved and done"
    end
```

### Sequence: asking the verification agent (A2A)

What happens inside the `assess_risk` tool. The agent card is fetched once and cached. The language model in the
verification agent only calls the scoring tool and repeats its answer, so the score is the same every time.

```mermaid
sequenceDiagram
    autonumber
    participant T as assess_risk (local tool)
    participant C as A2AAgent client
    participant V as Verification agent :8003
    participant L as Language model
    participant R as Scoring tool (rules.py)

    T->>C: invoke(facts as text)
    opt first use only, then cached
        C->>V: GET /.well-known/agent-card.json
        V-->>C: card: name, version, skill assess_change_risk
    end
    C->>V: A2A message
    V->>L: reasoning call
    L-->>V: call assess_change_risk
    V->>R: score_change_risk(facts)
    R-->>V: score, level, factors, action
    V->>L: second reasoning call with the result
    L-->>V: relays the result as text
    V-->>C: reply
    C-->>T: text, which is parsed into the verification result
    Note over T,R: The numbers come from the scoring tool.<br/>The model only calls it and relays the answer.
```

### Sequence: the live badge on the Case queue

Streamlit can only run code when the browser asks it to, so it cannot push a change to a browser. The menu is a small
fragment that re-runs every three seconds and reads one number from memory. It is cheap, and it does not interrupt
the page the colleague is working on.

```mermaid
sequenceDiagram
    autonumber
    participant A as Assistant (member's session)
    participant Q as Case queue (shared memory)
    participant F as Menu fragment (colleague's browser)
    actor Col as Colleague

    loop every 3 seconds, only this fragment re-runs
        F->>Q: unread_count()
        Q-->>F: number of open cases
        F-->>Col: badge shown, or hidden at 0
    end
    A->>Q: create_case
    Note over F,Q: Streamlit cannot push to a browser,<br/>so the next tick picks it up
    F->>Q: unread_count()
    Q-->>F: 1
    F-->>Col: red badge "1"
    Col->>Q: acknowledge
    F->>Q: unread_count()
    Q-->>F: 0
    F-->>Col: badge disappears
```

## The retrieval building blocks

The original two-page application is still here, and the pension assistant reuses its building blocks. This diagram
shows only that part: the layers inside `rag/` and `chat/`, and what they use. It is the part that is generic and could
serve any document.

```mermaid
flowchart TB
    subgraph UI["UI layer: ui/ + app.py (Streamlit)"]
        chat_page["chat_page"]
        rag_page["rag_page"]
        comps["components, theme"]
    end

    subgraph APP["Application / domain layer"]
        chat_svc["chat.service<br/>stream_reply()"]
        classic["rag.classic<br/>answer()"]
        agent["rag.agent<br/>build_agent(), tools"]
        rag_svc["rag.service<br/>RagService (facade)"]
    end

    subgraph CORE["Core RAG building blocks (pure or near-pure)"]
        chunking["rag.chunking"]
        embedder["rag.embeddings<br/>Embedder"]
        store["rag.vectorstore<br/>VectorStore"]
        models["rag.models, rag.prompts"]
    end

    subgraph INFRA["Infrastructure"]
        clients["clients.py<br/>OpenAI + Weaviate factories"]
        config["config.py<br/>Settings"]
        boot["bootstrap.py<br/>composition root"]
    end

    EXT1[("Azure OpenAI<br/>chat + embeddings")]
    EXT2[("Weaviate<br/>vector DB")]
    EXT3[("DuckDuckGo<br/>web search")]

    chat_page --> chat_svc
    rag_page --> rag_svc
    rag_page --> classic
    rag_page --> agent
    comps -.-> chat_page
    comps -.-> rag_page

    classic --> rag_svc
    agent --> rag_svc
    rag_svc --> chunking
    rag_svc --> embedder
    rag_svc --> store

    boot --> clients
    boot --> rag_svc
    chat_svc --> clients
    embedder --> EXT1
    chat_svc --> EXT1
    classic --> EXT1
    agent --> EXT1
    agent --> EXT3
    store --> EXT2
    clients --> config
```

### Uploading a PDF (indexing)

```mermaid
sequenceDiagram
    actor U as User
    participant P as rag_page
    participant S as RagService
    participant C as chunking
    participant E as Embedder
    participant V as VectorStore
    participant O as Azure OpenAI
    participant W as Weaviate

    U->>P: upload PDF
    P->>S: index_pdf(bytes)
    S->>C: extract_chunks(bytes, size, overlap)
    C-->>S: [Chunk(text, page), ...]
    S->>E: embed(texts)
    E->>O: embeddings.create (batches of 64)
    O-->>E: vectors
    E-->>S: vectors
    S->>V: reset()
    V->>W: drop + create collection
    S->>V: add(chunks, vectors)
    V->>W: batch insert
    S-->>P: chunk count
```

Note the order: vectors are computed **before** the collection is reset, so a failed embedding call cannot destroy a
working index.

### Asking a question (Agentic mode)

```mermaid
sequenceDiagram
    actor U as User
    participant P as rag_page
    participant A as Strands Agent
    participant L as LLM (Azure)
    participant S as RagService
    participant D as DuckDuckGo

    U->>P: question
    P->>A: agent(question)
    loop until the model answers
        A->>L: conversation + tool specs
        alt PDF search
            L-->>A: call search_document(query)
            A->>S: search_text(query)
            S-->>A: chunks with page numbers
        else fallback
            L-->>A: call search_web(query)
            A->>D: text search
            D-->>A: titles, snippets, URLs
        else done
            L-->>A: final answer
        end
    end
    A-->>P: answer
    P-->>U: answer + retrieved chunks
```

Classic mode skips the loop: `rag.classic.answer` calls `RagService.search_text` once and then makes a single LLM call.

Classic mode skips the loop: `rag.classic.answer` calls `RagService.search_text` once and then makes a single model call.
The pension assistant's `search_rules` tool uses the same `RagService`, pointed at its own collection
(`PensionSchemeRules`), loaded from `pension/scheme_rules.pdf` by `scripts/index_scheme_rules.py`.

## State: where things live

| State | Lives in | Survives a page refresh? | Survives a restart? |
|---|---|---|---|
| Conversation and the assistant's memory | A process-wide store keyed by member (`ui/pension_page.py`), with a copy in the browser session | **Yes** | No |
| Audit log, activity trail, case queue | One shared object (`ui/pension_state.py`, `st.cache_resource`), seen by every browser | Yes | No |
| Members, payments, beneficiaries, pot | In memory inside the two services | Yes | **No** (resets; `run_demo.sh --reset` also resets them) |
| Rules PDF vectors | Embedded vector database, files in `.weaviate_data/` | Yes | **Yes** |
| Uploaded PDF on the RAG page | The same vector database, a different collection | Yes | Yes |
| Settings and secrets | `.env`, read only by `config.py` | n/a | n/a |

## The Streamlit execution model (why the UI looks the way it does)

Streamlit **re-runs the page function on every interaction**. This drives several design choices:

- **State lives in `st.session_state`**, with keys defined as constants at the top of each page. The per-browser session
  is lost when the browser tab is refreshed, so the assistant and its conversation are also kept in a **process-wide
  store**, so a refresh does not wipe them.
- **One `Agent` per conversation** is kept. Creating a new one on each rerun would erase its memory. If a model call fails,
  the assistant is rebuilt so the next message starts from a clean state.
- **Heavy objects are process-wide singletons** (`lru_cache` in `config.py`, `clients.py` and `bootstrap.py`;
  `st.cache_resource` for the shared logs). Python modules are not re-imported on each rerun, so these are created once.
- **A paused run is held across reruns.** A confirmation is a return from the agent with `stop_reason == "interrupt"`.
  The page keeps the pending confirmations in the session, draws a card, disables the chat box, and resumes the agent
  when the member answers (see the sequence in [pension-assistant-tools-and-code-map.md](pension-assistant-tools-and-code-map.md), section 5).
- **Expensive work is guarded.** A PDF is indexed only when its filename differs from the one already indexed.
- **Live updates use a timed fragment.** Streamlit cannot push to a browser, so the menu badge polls cheaply.
- **Navigation is drawn by us.** `app.py` hides Streamlit's own menu and `ui/menu.py` draws the same links, so a link can carry a badge.

## Error handling

The rule: **fail closed for anything that moves money or changes a record, fail soft for anything the person only reads,
and never swallow an error without logging it.**

| Where | What can fail | What happens |
|---|---|---|
| A model call during a conversation (`ui/pension_page.py`, `_run`) | Timeout, dropped connection, any error | Logged. The member gets a plain-language message, the assistant is rebuilt, and a payment already waiting at the bank stays valid |
| A model call on the Chat and RAG pages | The same | Logged. A plain-language message with the technical name, and the RAG agent is rebuilt next time (`ui/components.py`, `explain_failure`) |
| Uploading a PDF (`ui/rag_page.py`) | The embedding service or the vector database | Logged. "Could not index ..." and the page stays usable |
| `assess_risk` (`pension/tools.py`) | The verification agent is unreachable or its reply is unusable | **Fails closed.** The stored verification is cleared and the model is told not to proceed, so the guard refuses the change |
| Creating a payment (`services/payments_mcp/service.py`) | The allowance lookup fails | **Fails closed.** No payment is created. Logged with the cause |
| A completed payment's notification to the pension service | The pension service is down | The payment stays "not notified", the failure is logged, and the next status read retries, so a credit is never lost |
| Web routes (`services/*/server.py`) | A body that is not a JSON object, or a missing or wrong-typed field | A clear **400** with a reason, never a 500 |
| The guard (`pension/approval.py`) | A bad amount, an unknown account, an invalid nomination | Cancels the tool call with an instruction for the model. It does not raise |
| The Reset button | A service is down | An error says which service failed. The page does not pretend the data was restored |
| The member overview (`ui/pension_page.py`) | A service stops between the health check and the call | A warning replaces the panel instead of a traceback |
| Start-up | Missing settings, a service that is not running | The page stops with a message that says what to do |

What is deliberately **not** done: no automatic retry of a *model* call beyond the client's own (3 retries, set in `config.py`),
because retrying an action the model chose could repeat a side effect. The guard's confirmation and the payment's
`request_key` are what make a manual retry safe.

Where the logs go: the app writes to `.run/app.log`, and each service writes to its own file in `.run/` (started with
`scripts/run_demo.sh`). Tests: `tests/test_error_handling.py`.

## Cross-cutting concerns

| Concern | Where / how |
|---|---|
| Configuration | `config.py` only. `.env` for local use. Add a field to `Settings` to add a setting. Timeouts and retries for model calls are set there. |
| Prompts | The RAG page's prompts in `rag/prompts.py`; the assistant's in `pension/agent.py`; the verification agent's in `services/verification_a2a/server.py`. |
| Business rules | `pension/rules.py` only. The rules PDF is tested against it (`tests/test_scheme_pdf.py`) so the two cannot drift apart. |
| Error handling | See [Error handling](#error-handling) above. |
| Logging | Python `logging` for failures in the app and in every service (the app log is `.run/app.log`, each service has its own file in `.run/`). There is an audit log and an activity trail for what the assistant did. There are **no** traces or metrics yet. |
| Security | The guard enforces identity and confirmation; services validate again; the bank and colleague routes are not tools. Real authentication does not exist (see limitations). |
| Testing | `tests/` holds unit tests with fakes, headless page tests, tests of the running services, and tests of the documentation itself. `scripts/` holds live scenarios against the real model. See [operations.md](operations.md). |
| Documentation | `tests/test_docs.py` fails if a document is not in the index, a path in a document does not exist, or a file is missing from the structure map. |

## Known limitations

This is **production-shaped, not production-ready**.

- **No real authentication.** The signed-in member and the colleague are chosen from drop-downs. The guard enforces the
  chosen identity, but nothing proves who the person is.
- **State is in memory.** Payments, beneficiaries and cases reset when the services restart. There is no database.
- **Mock bank.** The bank decision is a simulated page. Nothing real is called.
- **Single machine.** All four programs run on one computer. Nothing is containerised, scaled or load-tested.
- **The model is not deterministic.** Wording varies between runs, so the live scenarios assert on final state, not words.
  Which tools the model chooses can also vary, which is why safety does not depend on it.
- **No observability beyond logs.** No traces, no metrics, no alerting, no automated evaluation in a pipeline.
- **The RAG page is single-user and single-document.** Indexing replaces the whole collection, so two users would overwrite each other.
- **Embedded Weaviate** is a local convenience: one process, one machine.
- **The agent's tool order is prompt-enforced on the RAG page** (PDF first, web second). The model could ignore it. The pension assistant does not rely on this: its order is enforced by the guard.
- **Dependencies:** Strands and its extras are installed with `pip` from `requirements-agents.txt`, because Poetry's resolver does not finish on them. See [operations.md](operations.md).

[pension-assistant-plan.md](pension-assistant-plan.md) and [agentic-platform-on-aws.md](agentic-platform-on-aws.md) cover what a production version would change.
