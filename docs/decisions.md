# Architecture decision records

Short records of *why* things are the way they are. Format: context, decision, consequences.

## ADR-1: Layered package under `src/`, thin Streamlit pages

**Context.** The first version had two page scripts that each read `.env`, built an OpenAI client and mixed business
logic with widgets. Logic could not be imported or tested without running Streamlit.

**Decision.** Put all code in the `ai_chat_2026_12` package (`src/` layout). Pages in `ui/` only handle widgets and
session state; everything else is plain Python with no Streamlit import.

**Consequences.** Logic is unit-testable and reusable (for example from an API or CLI). More files and indirection than
a single script, which is the price of removing repetition.

## ADR-2: One `Settings` object, one client factory

**Context.** The endpoint was handled differently in two places (one passed it as is, one stripped and rebuilt it).

**Decision.** `config.Settings` is the only reader of environment variables and normalises the endpoint once.
`clients.py` is the only place SDK clients are created.

**Consequences.** One fix point for configuration bugs; clear start-up error for missing variables.

## ADR-3: Composition root (`bootstrap.py`) and constructor injection

**Decision.** Services receive their collaborators in `__init__`; `bootstrap.get_rag()` is the single place that picks
concrete classes.

**Consequences.** Tests pass fakes (`tests/test_rag_service.py`). Swapping Weaviate or the embedding provider is a
one-file change. Slightly more ceremony than module-level globals.

## ADR-4: `RagService` facade

**Context.** The UI, the classic pipeline and the agent tools all need "index a PDF" and "search the PDF".

**Decision.** Expose one small facade (`index_pdf`, `search`, `search_text`, `count`, `sample`) over the embedder and
vector store.

**Consequences.** Callers never touch Weaviate or embeddings directly. Adding a reranker or hybrid search means
changing `RagService`, not its callers.

## ADR-5: Bring-your-own vectors, `VectorStore` isolates Weaviate

**Decision.** Weaviate's vectorizer is `none`; we embed with Azure OpenAI and store vectors ourselves. All Weaviate calls
are in `rag/vectorstore.py`.

**Consequences.** The embedding model is our choice and is shared with query embedding. Re-indexing is required when the
model changes. Replacing Weaviate affects one file.

## ADR-6: Embedded Weaviate for development

**Context.** The team's network blocked container image pulls (TLS interception, then Docker Hub rate limits).

**Decision.** Use `weaviate.connect_to_embedded`, with a fallback that first connects to an already-running instance.

**Consequences.** Zero infrastructure to start. Single process and machine; not suitable for production
(see `operations.md`). The reuse-first logic exists because the embedded process outlives Streamlit reloads.

## ADR-7: Tool policy in the prompt, not in code

**Decision.** "Search the PDF first; use the web only if the PDF has nothing relevant" is expressed in `AGENT_PROMPT`;
the agent decides the order.

**Consequences.** Flexible and cheap to change, and the model can retry with better queries. Not guaranteed: the model
could ignore it. If a hard guarantee is required, enforce it in code (for example, only register `search_web` after a
PDF search returned no hits).

## ADR-8: One agent per conversation, kept in `session_state`

**Context.** Streamlit reruns the script on every interaction, so a locally created agent forgets everything.

**Decision.** Store the `Agent` in `st.session_state`; drop it on "Clear conversation" or when a new PDF is indexed.

**Consequences.** Follow-up questions work. Memory is per browser session and lost on server restart.

## ADR-9: Embed before reset when indexing

**Decision.** `RagService.index_pdf` computes all vectors first and only then resets the collection.

**Consequences.** A failed embedding call (wrong deployment name, rate limit) cannot wipe the previously working index.

## ADR-10: Strands and `ddgs` installed outside Poetry's resolver

**Context.** Poetry's resolver does not terminate in reasonable time for `strands-agents` under
`requires-python = ">=3.15"`.

**Decision.** Install them with `pip` in the Poetry environment and declare them in `pyproject.toml`.

**Consequences.** `poetry.lock` is incomplete. This is technical debt to fix before CI/CD. See `operations.md`.
