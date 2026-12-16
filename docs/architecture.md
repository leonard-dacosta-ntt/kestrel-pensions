# Architecture

## What the application is

A Streamlit web app with two pages:

- **Chat**: a plain chatbot on an Azure OpenAI model.
- **Agentic RAG**: upload a PDF, ask questions about it. The answer is grounded in the PDF (with page citations) and
  falls back to a web search only when the PDF has nothing relevant.

## Design goals

1. **No repetition.** Configuration, client creation, prompts and UI pieces each exist in exactly one place.
2. **Business logic is testable.** Nothing important runs only inside a Streamlit page.
3. **Replaceable infrastructure.** Weaviate, the embedding model and the LLM sit behind small classes, so swapping one
   touches one file.
4. **Thin UI.** Pages translate between widgets and services. They contain no retrieval or prompt logic.

## Layers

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

### The dependency rule

Dependencies point **downwards only**:

```
ui  ->  chat / rag (application)  ->  rag building blocks  ->  clients / config
```

- `ui/` may import services. Services **never** import `ui/` or `streamlit`.
- `rag/` classes receive their collaborators through constructors. They do not create clients themselves.
- Only `config.py` reads environment variables. Only `clients.py` constructs SDK clients.
  Only `bootstrap.py` wires concrete objects together.

If you find yourself importing `streamlit` outside `ui/` and `app.py`, the code is in the wrong layer.

## Key components

| Component | Responsibility |
|---|---|
| `config.Settings` | Immutable settings read once from the environment. Normalises the Azure endpoint. Fails with a clear `ConfigError` listing every missing variable. |
| `clients` | `get_openai_client()` and `get_weaviate_client()`: created once, cached. The Weaviate factory reuses an already-running instance before starting an embedded one. |
| `bootstrap.get_rag()` | The **composition root**: builds `Embedder` + `VectorStore` and hands them to `RagService`. The only place that knows which concrete classes are used. |
| `rag.service.RagService` | **Facade** used by everything else: `index_pdf`, `search`, `search_text`, `count`, `sample`. |
| `rag.chunking` | Pure functions: PDF bytes to `Chunk`s. No network. |
| `rag.embeddings.Embedder` | Text to vectors, in batches. |
| `rag.vectorstore.VectorStore` | The **only** module that knows Weaviate's API. |
| `rag.classic` | Classic RAG: one retrieval, one LLM call. |
| `rag.agent` | Agentic RAG: a Strands agent with `search_document` and `search_web` tools. |
| `rag.prompts` | Every prompt string. |
| `chat.service` | Streams a chat reply. |
| `ui/*` | Widgets and `st.session_state` only. |

## How a request flows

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

## The Streamlit execution model (why the UI looks the way it does)

Streamlit **re-runs the page function on every interaction**. This drives several design choices:

- **State lives in `st.session_state`**, with keys defined as constants at the top of each page
  (`MESSAGES`, `INDEXED_FILE`, `AGENT`).
- **One `Agent` per conversation** is stored in `session_state`. Creating a new one on each rerun would erase its
  memory. "Clear conversation" and uploading a new PDF drop it to start fresh.
- **Heavy objects are process-wide singletons** (`lru_cache` in `clients.py` and `bootstrap.py`). Python modules are not
  re-imported on each rerun, so these are created once, not once per click.
- **Expensive work is guarded.** A PDF is indexed only when its filename differs from the one already indexed.

## Cross-cutting concerns

| Concern | Where / how |
|---|---|
| Configuration | `config.py` only. `.env` for local dev. Add a field to `Settings` to add a setting. |
| Prompts | `rag/prompts.py` only. |
| Error handling | UI pages catch failures and show `st.error`; the agent's web tool returns errors as text so the model can explain them; missing config stops the app at start-up with an actionable message. |
| Testing | `tests/`: chunking and config are pure. `RagService` is tested with fakes (no network, no Weaviate). |
| Logging | Not yet implemented. See `operations.md`, "Towards production". |

## Known limitations

- **Single-user, single-document.** Indexing replaces the whole collection. Two users would overwrite each other.
- **Embedded Weaviate** is a local-development convenience: one process, one machine.
- **No authentication, rate limiting or observability.**
- **The agent's tool order is prompt-enforced**, not code-enforced. The model could ignore "PDF first".
- **`poetry.lock` is out of date.** See `operations.md`.

## Multi-process demo: the pension assistant

The hackathon demo adds a second shape to the application: one Streamlit process hosting the assistant, and three
separate service processes reached only over network contracts.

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
