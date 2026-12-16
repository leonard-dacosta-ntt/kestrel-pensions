# AI Chat, Agentic RAG and a pension assistant demo

A Streamlit application that grew into a small, complete example of an **agentic application**: a language model that
reasons and calls tools, a vector database for retrieval, separate tool servers (MCP), a second agent (A2A), and a human
who confirms every risky step. Everything is fictional: the provider "Kestrel Pensions", the people, the accounts, the amounts.

New to the code? Start with **[docs/study-guide.md](docs/study-guide.md)**: it gives a reading order and exercises.

## The four pages

| Page | What it is |
|---|---|
| **My pension** (default) | A fictional pension assistant. Pay in a one-off contribution and change beneficiaries by talking to it. Uses RAG, tools, MCP, A2A and human confirmation |
| **Case queue** | What a colleague sees: requests the assistant handed over (security reviews, extra-support cases, beneficiaries under 18). A colleague can acknowledge, approve and apply, or reject |
| **Chat** | A plain chatbot on the same model |
| **Agentic RAG** | Upload a PDF and ask about it; the agent searches the PDF first and the web only as a fallback |

## Run it

```bash
poetry install
poetry run pip install -r requirements-agents.txt                # Poetry's resolver hangs on Strands, so pip installs these (pinned)
cp .env.example .env                                              # then fill in your Azure OpenAI details
scripts/run_demo.sh                                               # starts 3 services and the app (add --reset for clean data)
```

Open http://localhost:8501. **My pension** has a *Demo prompts* panel with ready-to-paste requests and what to expect.

`.env` needs:

```
AZURE_OPENAI_ENDPOINT=...            # https://<resource>.openai.azure.com/openai/v1
AZURE_OPENAI_API_KEY=...
AZURE_COMPLETION_MODEL=...           # your chat DEPLOYMENT name
AZURE_OPENAI_EMBEDDING_DEPLOYMENT=text-embedding-3-small
```

The vector database runs embedded inside the app (files in `.weaviate_data/`), so no container is needed.

## Check it

```bash
poetry run pytest                                  # automated tests (the live-service tests skip if the services are down)
poetry run ruff check .                            # lint
poetry run python scripts/run_scenarios.py         # five scenarios against the real model, checking the final state
```

More live checks and what each does are listed in [docs/operations.md](docs/operations.md).

## What is where

```
app.py                       entry point: pages and navigation
src/ai_chat_2026_12/
  config.py, clients.py      settings (the only place env vars are read) and the client factories
  pension/                   the assistant: rules, tools, the safety guard, audit, case queue
  services/                  three SEPARATE programs: pension (MCP), payments (MCP), verification (A2A agent)
  rag/                       reusable retrieval blocks: chunking, embeddings, vector store, classic and agentic RAG
  chat/                      the plain chat page's logic
  ui/                        Streamlit pages and cards (the only code allowed to import streamlit)
scripts/                     run the demo, build the rules PDF, live scenario checks
tests/                       automated tests
docs/                        all documentation
```

The complete file-by-file map is in [docs/project-structure.md](docs/project-structure.md).

## The ideas, in four lines

- **The model reads and talks.** It understands requests, picks tools and writes replies.
- **Code decides.** Amounts, limits, risk scores, identity and confirmation come from tested code, never from the model.
- **People authorise.** The member confirms every payment and change, the bank authorises the payment, and a colleague
  approves anything that needs review. The assistant has no way to do those steps itself.
- **Pieces only talk over contracts.** MCP, A2A and plain web routes, so each program can be replaced on its own.

## Documentation

[docs/README.md](docs/README.md) is the index. The most useful starting points:

| To learn... | Read |
|---|---|
| In what order to study this | [study-guide.md](docs/study-guide.md) |
| How the language model is used and what it is not allowed to do | [pension-assistant-llm-usage.md](docs/pension-assistant-llm-usage.md) |
| Every tool, and what each file does | [pension-assistant-tools-and-code-map.md](docs/pension-assistant-tools-and-code-map.md) |
| What the demo must do, with rules, data and scenarios | [pension-assistant-requirements.md](docs/pension-assistant-requirements.md) |
| How retrieval works step by step | [rag-pipeline.md](docs/rag-pipeline.md) |
