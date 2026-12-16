# Project structure

```
ai_chat_2026_12/
├── app.py                      # Entry point: page config, theme, settings check, navigation
├── pyproject.toml              # Dependencies + pytest/ruff config
├── .env                        # Local secrets (git-ignored)
├── .env.example                # Template listing every variable
├── .gitignore
├── README.md                   # Quick start
├── docs/                       # This documentation
├── src/ai_chat_2026_12/
│   ├── config.py               # Settings: the only reader of environment variables
│   ├── clients.py              # OpenAI + Weaviate client factories (cached)
│   ├── bootstrap.py            # Composition root: wires RagService together
│   ├── chat/
│   │   └── service.py          # stream_reply(): plain chat
│   ├── rag/
│   │   ├── models.py           # Chunk, Hit, format_hits
│   │   ├── chunking.py         # chunk_text, extract_chunks (PDF -> chunks)
│   │   ├── embeddings.py       # Embedder: text -> vectors
│   │   ├── vectorstore.py      # VectorStore: the only Weaviate-aware module
│   │   ├── service.py          # RagService facade: index / search / inspect
│   │   ├── prompts.py          # All prompt text
│   │   ├── classic.py          # Classic RAG pipeline
│   │   └── agent.py            # Agentic RAG: tools + build_agent()
│   └── ui/
│       ├── theme.py            # CSS + hero banner
│       ├── components.py       # Shared widgets: message, history, clear button
│       ├── chat_page.py        # Chat page
│       └── rag_page.py         # RAG page
└── tests/
    ├── test_chunking.py        # Pure logic
    ├── test_config.py          # Settings and endpoint normalisation
    └── test_rag_service.py     # RagService with fakes
```

## Organising principle

Code is grouped by **responsibility and layer**, not by file type. Two questions place any new code:

1. *Does it touch Streamlit?* Yes: `ui/`. No: somewhere else, and it must not import `streamlit`.
2. *Which external system does it talk to?* Weaviate: `rag/vectorstore.py`. Embeddings: `rag/embeddings.py`.
   Chat LLM: `chat/` or `rag/classic.py` / `rag/agent.py`. Env vars: `config.py` only.

## Naming and conventions

- **Services are classes** that receive dependencies in `__init__` (`Embedder`, `VectorStore`, `RagService`). That is what
  lets tests pass fakes.
- **Pure logic is functions** (`chunk_text`, `format_hits`).
- **Data crossing layers is a small frozen dataclass** (`Chunk`, `Hit`), not a raw dict or SDK object.
- **Constants** (session keys, prompts, tuning defaults) are named at the top of the module or in `Settings`, never
  repeated as string literals.
- **Type hints** on all public functions. `ruff` enforces imports and common bugs (`ruff check .`, `ruff format .`).

## Recipes

### Add a setting

1. Add a field to `Settings` (with a default if optional) and read it in `Settings.from_env`.
2. Add it to `.env.example`.
3. Add a case to `tests/test_config.py`.

### Add a tool to the agent

1. In `rag/agent.py`, inside `make_tools`, add a function decorated with `@tool`. Write the docstring as instructions
   to the model (what it does, when to use it, what each argument means).
2. Return it from `make_tools`.
3. Update `AGENT_PROMPT` in `rag/prompts.py` if the tool changes the policy (for example when to prefer it).

### Add a page

1. Create `ui/<name>_page.py` with a `render()` function. Keep logic in a service, not here.
2. Register it in `app.py`: `st.Page(<name>_page.render, title=..., icon=..., url_path=...)`.
3. Use `ui/components.py` and `ui/theme.py` instead of copying widgets or CSS.

### Swap the vector database

Re-implement `VectorStore` (`reset`, `add`, `search`, `count`, `sample`) against the new database and change one line
in `bootstrap.get_rag()`. Nothing else should need to change. If something else does, a layer boundary was crossed.

### Change the chunking strategy

Edit `rag/chunking.py` (or tune `chunk_size` / `chunk_overlap` in `Settings`). Add a test in `tests/test_chunking.py`,
then re-upload the PDF, because existing vectors were built from the old chunks.

### Use a different LLM or embedding model

- Chat/agent: change `AZURE_COMPLETION_MODEL`.
- Embeddings: change `AZURE_OPENAI_EMBEDDING_DEPLOYMENT` **and re-index**. Vectors from different models cannot be
  compared.

## Pension assistant demo (added for the hackathon)

Four processes, one package (see [pension-assistant-plan.md](pension-assistant-plan.md)):

```
src/ai_chat_2026_12/
  pension/                       # the assistant (runs inside the Streamlit process)
    rules.py                     # ALL business rules, limits and scoring: the single source of truth (pure)
    mock_data.py                 # fictional members with relative dates
    agent.py                     # builds the Strands assistant; connects to the two MCP services; system prompt
    approval.py                  # guard hook: member enforcement, verification gate, confirmation interrupts, audit
    tools.py                     # local tools: search_rules, calculate_contribution, validate_nomination, assess_risk (A2A), create_case
    context.py                   # per-session state and MCP/A2A access
    audit.py                     # audit log, activity trail, colleague case queue
    knowledge.py                 # scheme-rules PDF indexed into its own vector collection
    scheme_rules.pdf             # generated by scripts/make_scheme_pdf.py
    models.py                    # the Azure OpenAI model used by agents
  services/                      # separate processes; never import each other or the UI
    pension_mcp/                 # MCP server (8001): overview, nominations; internal contribution notification
    payments_mcp/                # MCP server (8002) + bank simulation routes (not agent tools)
    verification_a2a/            # Strands agent served over A2A (8003); deterministic scoring tool
  ui/
    pension_page.py              # My pension + assistant + cards + bank panel + transparency panels
    colleague_page.py            # case queue
    cards.py                     # confirmation cards and mock bank panel (native, from real tool arguments)
    pension_state.py             # shared audit/activity/case state across members
scripts/
  run_demo.sh                    # start everything; --reset restores demo data
  run_scenarios.py               # S1 to S5 against live services and model, asserting final state
  run_ui_scenario.py             # S1 through the real page, clicking every card
  make_scheme_pdf.py             # regenerates the fictional rules PDF
tests/
  test_pension_rules.py, test_pension_service.py, test_payments_service.py, test_verification_tool.py,
  test_approval.py, test_pension_tools.py, test_scheme_pdf.py, test_import_boundary.py, test_neutrality.py,
  test_services_http.py (needs services), test_pension_ui.py (headless UI, scripted assistant), pension_fakes.py
```

Rules that keep the demo honest: the assistant cannot authorise a payment (only the bank simulation route can), cannot
credit a pension (the payments service notifies the pension service), and cannot choose another member's data (the guard
hook overwrites `member_id`). `tests/test_import_boundary.py` and `tests/test_approval.py` enforce these.
