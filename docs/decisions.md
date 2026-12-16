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

**Consequences.** Follow-up questions work. On the RAG page, memory is per browser session and lost on server restart. The pension assistant goes further (ADR-14): its conversation is also kept in a process-wide store, so a browser refresh does not lose it.

## ADR-9: Embed before reset when indexing

**Decision.** `RagService.index_pdf` computes all vectors first and only then resets the collection.

**Consequences.** A failed embedding call (wrong deployment name, rate limit) cannot wipe the previously working index.

## ADR-10: Strands, `ddgs` and `fpdf2` installed outside Poetry's resolver

**Context.** Poetry's resolver does not terminate in reasonable time for `strands-agents` under
`requires-python = ">=3.15"` (it backtracks through hundreds of `botocore` versions).

**Decision.** Keep them out of `pyproject.toml` and install them with `pip` from `requirements-agents.txt`, with exact
versions. Everything else stays in `pyproject.toml` and `poetry.lock`, and the lock is kept consistent.

**Consequences.** Two install steps instead of one, but the lock file is valid and the versions are pinned. The fix is to
resolve once in CI or relax `requires-python`. See `operations.md`, "Dependency note".

## ADR-11: Rules are enforced by code around the model, never by the prompt

**Context.** A language model can be talked out of an instruction, and it can be wrong. The pension assistant moves
money and changes records.

**Decision.** Every limit, score and threshold lives in `pension/rules.py`. The identity of the member, the need for a
verification, the confirmation and the audit are enforced by a guard hook (`pension/approval.py`) that runs before every
tool call. The prompt describes behaviour, but nothing depends on the model obeying it.

**Consequences.** A fooled model still cannot move money. The guard and the rules are unit-tested without a model. The
cost is some duplication of intent between the prompt and the guard, which is deliberate: the prompt makes the model
behave well, the guard makes misbehaviour harmless.

## ADR-12: The assistant has no tool that can finish a payment or credit a pension

**Decision.** The assistant can start a payment and read its status. Completing it is a route used by the (simulated)
bank, and crediting the pension is a notification from the payments service to the pension service. Neither is an MCP
tool, and `tests/test_import_boundary.py` checks that.

**Consequences.** The strongest guarantee available is a tool that does not exist, because there is nothing for a model to
be tricked into calling. The cost is that the demo needs a bank simulation page.

## ADR-13: Separate programs that talk only over MCP, A2A and HTTP

**Decision.** The pension service, the payments service and the verification agent are separate processes. They never
import each other or the interface, and only share the pure `rules.py` and `mock_data.py`.

**Consequences.** Each can be replaced or deployed on its own, and the boundaries are real, which is what the demo is
meant to show. It costs more moving parts than one process: four programs to start and to keep consistent. The
verification agent is an agent mainly to show the pattern; its scoring is deterministic, and a plain service would also
work (see `agents-vs-microservices.md`).

## ADR-14: A process-wide store for the conversation, plus a shared queue

**Context.** Streamlit keeps `st.session_state` per browser tab, so a refresh lost the conversation and the case queue
could not be seen by a colleague in another browser.

**Decision.** Keep each member's conversation in a process-wide store (`st.cache_resource`), and the audit log, activity
trail and case queue as one shared object.

**Consequences.** A refresh resumes the conversation, and a colleague sees a member's case. It is a single-user demo
store: two people driving the same member would share a conversation, and everything is lost when the app restarts.

## ADR-15: The menu badge polls; it is not pushed

**Context.** A colleague should see a badge with the number of unread cases, updating when a case arrives. Streamlit can
only run code when the browser asks it to, and has no supported way to push to a browser.

**Decision.** Hide Streamlit's own menu, draw the links ourselves (`ui/menu.py`), and refresh them with a fragment that
re-runs every 3 seconds and reads one number from memory.

**Consequences.** The badge lags by up to 3 seconds, the cost is negligible, and it does not interrupt the page being used.
A background thread that forces a rerun would be real push, but it relies on Streamlit internals that may change.

## ADR-16: AG-UI is not used

**Context.** AG-UI is a protocol between an agent served as a backend and a separate front end. Here the assistant runs in
the same Python process as the Streamlit pages, and Strands interrupts already give us the pause and the approval card.

**Decision.** Do not adopt AG-UI. Keep the in-process call and the native cards.

**Consequences.** Nothing to build or run for the demo. There is no Streamlit client for AG-UI to reuse, and AG-UI would
also need an agent that resumes from stored state, which this demo does not have. Revisit if the interface becomes a real
web front end, if the agent is deployed as its own service, or if several clients must share one assistant. The
assessment and options are in `open-ui-standards.md`, section 12 (researched, not built).

## ADR-17: Fail closed for actions, fail soft for reading, and never swallow an error

**Decision.** If a check that guards a payment or a change cannot be completed (verification unreachable, allowance
lookup failed), nothing happens and the model is told not to proceed. If something the person only reads fails, the page
says so in plain words and stays usable. Every handler that catches a broad exception logs it. Malformed requests to a
route get a 400 with a reason, never a 500.

**Consequences.** Safe by default, and failures are diagnosable from the logs. Model calls are not automatically retried
beyond the client's own retries, because repeating an action the model chose could repeat a side effect. See
`architecture.md`, "Error handling".

## ADR-18: The assistant's reply is streamed into the page, with plain-language steps

**Decision.** The My pension page runs the assistant with Strands' `stream_async` and draws the words with
`st.write_stream` as they arrive. While a tool runs, a status line says what the assistant is doing ("Checking the
scheme rules…"), using a fixed label per tool and never the tool's name. `ui/streaming.py` bridges the async stream to
Streamlit's synchronous script with a helper thread and a queue, and re-raises any failure in the page's own thread so
the error handling of ADR-17 still applies.

**Consequences.** The member sees progress within about two seconds instead of a spinner for the whole run. The streamed
text is temporary: when the run ends the page re-draws from the stored chat, so a confirmation card still replaces any
text and the raw confirmation data is never shown. The Chat and RAG pages already streamed and are unchanged.

The stream also shows the model's own short summary of its thinking (the model is asked for a reasoning summary only for
the assistant) and each tool call the moment the model names it, then its input and result. The first words used to come
only after several seconds of silent thinking and tool use; now something appears within about a second.
