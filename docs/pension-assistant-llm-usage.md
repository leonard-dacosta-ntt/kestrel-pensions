# How the language model is used

What the language model (LLM) does in the pension assistant, what it deliberately does **not** do, how much it is used,
and where each part lives. Measured figures come from real runs against the Azure OpenAI deployment in `.env`.

Companion documents: [tools and code map](pension-assistant-tools-and-code-map.md),
[plan](pension-assistant-plan.md), [requirements](pension-assistant-requirements.md).

## Contents

1. [In one paragraph](#1-in-one-paragraph)
2. [The three places a model is used](#2-the-three-places-a-model-is-used)
3. [What the LLM decides, and what code decides](#3-what-the-llm-decides-and-what-code-decides)
4. [One request, step by step](#4-one-request-step-by-step)
5. [How much it is used (measured)](#5-how-much-it-is-used-measured)
6. [What protects the member if the model is wrong](#6-what-protects-the-member-if-the-model-is-wrong)
7. [Configuration and where things live](#7-configuration-and-where-things-live)
8. [When the model fails or is slow](#8-when-the-model-fails-or-is-slow)
9. [Testing something non-deterministic](#9-testing-something-non-deterministic)
10. [Changing or swapping the model](#10-changing-or-swapping-the-model)
11. [Limits of this document](#11-limits-of-this-document)

---

## 1. In one paragraph

The LLM is the assistant's **reader and talker**, not its calculator or its authority. It understands what the member
asked, chooses which tools to call and with what arguments, reads the tool results, and writes the reply. Everything
that carries risk, meaning money, limits, risk scores, identity, confirmation and authorisation, is done by ordinary code
that the model can request but cannot override.

## 2. The three places a model is used

| # | Where | Which model | What it does | Defined in |
|---|---|---|---|---|
| 1 | **The pension assistant** (a Strands agent, in the app process) | The **chat deployment**, `AZURE_COMPLETION_MODEL` | Reads the message and the system prompt, picks tools, fills in their arguments, reads results, writes the reply. Several calls per request | `pension/agent.py` (prompt and agent), `pension/models.py` (the model) |
| 2 | **The verification agent** (separate process, A2A) | The same chat deployment | Receives facts, calls its single scoring tool once, and returns that tool's JSON **unchanged**. The score is not the model's | `services/verification_a2a/server.py` |
| 3 | **Embeddings** for the rules search | The **embedding deployment**, `AZURE_OPENAI_EMBEDDING_DEPLOYMENT` (`text-embedding-3-small`) | Turns the rules document and each search query into vectors so the vector database can find the right passages. Not a chat model | `rag/embeddings.py`, used through `rag/service.py` |

The Chat page and the Agentic RAG page also call the model, but they are separate features and not part of this assistant.

**Not using a model at all:** the pension service, the payments service (MCP servers), the bank simulation, the case
queue, the audit log, the scoring rules, and the confirmation cards.

## 3. What the LLM decides, and what code decides

| Question | Decided by |
|---|---|
| What does the member want (pay in, change beneficiaries, ask a question)? | **LLM** |
| Which tool should be called next, and with what arguments? | **LLM** |
| Is a detail missing, so that the assistant should ask? | **LLM** (prompted to ask, never to guess) |
| How the reply is worded | **LLM** |
| Whether it is **safe** to proceed: verification passed, limits respected | **Code**: the guard, `pension/approval.py` |
| The amount added, the total, the yearly allowance left, the maximum payable | **Code**: `pension/rules.py` |
| The risk score and level | **Code**: `pension/rules.py` (`score_change_risk`) |
| Whether beneficiary shares are valid and whether anyone is under 18 | **Code**: `pension/rules.py`, checked again by the pension service |
| Whose data is read | **Code**: the guard overwrites `member_id` with the signed-in member |
| Whether a payment or change **happens** | **The member** (confirmation card), then **the bank**; a colleague for under-18 cases |
| What the confirmation card shows | **Code**: rendered from the real tool arguments |

The model can *ask* for an action. It cannot *perform* one: the only paths to money or beneficiaries go through the guard,
the member's confirmation and, for payments, the member's authorisation at the bank.

## 4. One request, step by step

"Pay in £3,000 and add my spouse Taylor as a beneficiary":

| Step | LLM involved? | What happens |
|---|---|---|
| 1 | **Yes** | The model reads the message and decides to look up the rules first (`search_rules`) |
| 2 | Embedding model | The query becomes a vector; the vector database returns the matching passages with page numbers |
| 3 | **Yes** | The model reads the passages and asks for the member's overview and beneficiaries (MCP tools) |
| 4 | No | Pension service returns the data |
| 5 | **Yes** | The model calls `calculate_contribution` and `validate_nomination` |
| 6 | No | `rules.py` computes £750 added, £3,750 total, £8,750 yearly after; shares checked |
| 7 | **Yes** (a short call in another process) | The model calls `assess_risk`; the verification agent wraps the scoring tool's JSON |
| 8 | No | The score is calculated by `rules.py` |
| 9 | **Yes** | The model asks to create the payment |
| 10 | No | **The guard** recomputes the amounts, then **pauses**. The card is drawn from code values |
| 11 | No | The member confirms and then authorises at the (mock) bank |
| 12 | **Yes** | The model checks the status, then asks to update the beneficiaries |
| 13 | No | The guard pauses again; the member confirms; the pension service validates and applies |
| 14 | **Yes** | The model writes the closing summary with a rules citation |

Each "Yes" is one **reasoning cycle**: a round trip to the model with the whole conversation so far.

The loop behind that table is the same for every request. The framework calls the model, runs whichever tool the model
asks for (through the guard), adds the result to the conversation, and calls the model again, until the model answers
in words:

```mermaid
sequenceDiagram
    autonumber
    participant S as Strands agent loop
    participant M as Language model
    participant G as Guard hooks
    participant T as Tool (local or MCP)

    S->>M: system prompt + conversation so far + tool list
    loop until the model answers in words instead of asking for a tool
        M-->>S: "call this tool with these arguments"
        S->>G: before_tool_call
        alt allowed
            G-->>S: continue (arguments may have been changed)
            S->>T: run the tool
            T-->>S: result
        else blocked
            G-->>S: cancel, with a message written for the model
        end
        S->>G: after_tool_call (activity trail and audit)
        S->>M: add the result (or the cancel message), ask again
    end
    M-->>S: final reply text
    Note over S,M: Every trip to the model is one reasoning cycle.<br/>It sends the whole conversation each time.
```

The full journey of one request through every program is drawn in [architecture.md](architecture.md) (sequence: paying in).

## 5. How much it is used (measured)

Measured with **`scripts/measure_model_usage.py`**, scenario S1 (the request above), on the Azure deployment in `.env`.
These figures are for the **pension assistant only**; they leave out the verification agent's short calls and the
embedding calls (one per rules search).

| Run | Reasoning cycles | Input tokens | Output tokens | Total tokens | Tool calls | Time |
|---|---|---|---|---|---|---|
| Run 1 | 12 | 42,277 | 1,378 | 43,655 | 10 | about 30 s |
| Run 2 | 12 | 41,129 | 1,156 | 42,285 | 10 | 28 s |

Tool calls in a run: 2 rules searches, then one each of the overview, beneficiaries, validate, calculate, risk check,
create payment, payment status and update beneficiaries.

**Reading the numbers**

- **Input tokens dominate** (about 3,400 per cycle). Every cycle re-sends the system prompt, all tool descriptions and
  the conversation so far. Output is small: the model mostly emits short tool calls and one closing reply.
- **Cost scales with cycles × context size.** A request that needs more steps costs more, and a long conversation makes
  every later cycle larger. A shorter prompt, fewer tools, prompt caching or a smaller model for simple steps are the
  levers (see section 10). No prices are quoted here because they depend on your Azure agreement.
- **Latency is cycles × model round trip.** About 12 cycles at 2 to 3 seconds each, plus tool time, is why S1 takes
  roughly half a minute. Simple questions (for example the guidance question) use one or two cycles and answer in seconds.
- **Numbers vary between runs.** The model chooses its own path, so cycles and tokens move by a few percent; both runs above
  had the same 12 cycles and 10 tool calls.

Reproduce: `poetry run python scripts/measure_model_usage.py` (it resets the demo data before and after).

## 6. What protects the member if the model is wrong

A model can misread a request, skip a step, or phrase something badly. These are the layers that stop that becoming a
bad outcome (details in [the code map](pension-assistant-tools-and-code-map.md#5-the-guard-rules-that-run-before-every-tool)):

| If the model... | What stops it |
|---|---|
| asks to read another member's data | The guard overwrites `member_id` with the signed-in member |
| tries to pay or change beneficiaries without a risk check | The guard refuses until a matching, non-escalated verification exists |
| passes the wrong amount | The guard recomputes the amount and limits; the card shows the computed figures; the member confirms or edits |
| skips asking the member | It cannot: only an explicit confirm or edit lets the tool run, and anything else cancels |
| tries to authorise a payment or credit a pension | No tool exists for that; those are routes the model cannot call |
| treats text in a name field as an instruction | Prompted to treat it as data; and the guard and server-side validation still apply, so such text cannot move money |
| says something inaccurate in prose | The card, the audit log and the services hold the true values; the live scenarios check final **state**, not wording |
| goes in circles | Each request is bounded by the agent loop; failures are caught and the assistant is rebuilt (section 8) |

What the model **can** still get wrong: the wording of a reply, a misreading that the member then catches on the
confirmation card, and being unnecessarily repetitive (for example repeating a read-only lookup). These affect quality
and speed, not safety.

## 7. Configuration and where things live

| What | Where |
|---|---|
| Which chat model | `AZURE_COMPLETION_MODEL` in `.env` (the Azure **deployment** name) |
| Which embedding model | `AZURE_OPENAI_EMBEDDING_DEPLOYMENT` in `.env` (default `text-embedding-3-small`) |
| Endpoint and key | `AZURE_OPENAI_ENDPOINT`, `AZURE_OPENAI_API_KEY` in `.env` (read only by `config.py`) |
| Timeouts and retries | `config.py` `http_options()`: 30 s to connect, 120 s to reply, 3 retries; used by every model client |
| The assistant's instructions | `SYSTEM_PROMPT` in `pension/agent.py` |
| How the model is built for agents | `pension/models.py` `build_model()` (a Strands `OpenAIResponsesModel`) |
| The verification agent's instructions | `SYSTEM_PROMPT` in `services/verification_a2a/server.py` |
| What the model is allowed to call | `pension/tools.py` (local tools) and the MCP servers' tool lists |

The model is reached through the OpenAI-compatible endpoint that Azure exposes (`.../openai/v1/`), using the standard
OpenAI client, so no cloud-specific agent platform is involved.

## 8. When the model fails or is slow

- **Timeouts and retries:** every client waits up to 30 s to connect and 120 s for a reply, with 3 retries (`config.py`).
- **A failed request:** `ui/pension_page.py` catches it, writes the full error to `.run/app.log`, and tells the member in plain
  words ("The AI service did not answer in time...") with the technical name in brackets.
- **Recovery:** the assistant is **rebuilt**, because a half-finished step could leave it unable to continue. The chat on screen
  is kept; the assistant's memory is not, and the message says so. A payment already waiting at the bank stays valid, and
  nothing moves without the member's confirmation and the bank's authorisation, so retrying is safe.
- **Verification unavailable:** if the verification agent cannot be reached or returns something unusable, the change is **not**
  processed (it fails closed).

## 9. Testing something non-deterministic

The model's wording and exact path vary, so tests are layered:

| Layer | How | Runs where |
|---|---|---|
| The logic the model must not own: amounts, limits, scoring, validation | Unit tests with exact expected values | `pytest`, no model needed |
| The guard: identity, verification gate, confirmations | Tests with scripted events, including "anything but confirm cancels" | `pytest`, no model needed |
| The pages: cards, bank panel, queue, recovery from a timeout | Headless tests with a **scripted fake assistant** | `pytest`, no model needed |
| The whole thing with the real model | Live scenarios that assert **final state and tool calls**, not sentences: balances, beneficiaries, cases, audit entries | `scripts/run_scenarios.py`, `run_edge_scenarios.py`, `run_approval_scenario.py`, `run_demo_prompts.py`, `run_ui_scenario.py` |

In the live runs so far the model has followed the instructions on every checked outcome, but a different model or prompt
could behave differently, which is why the safety-critical parts do not depend on it.

## 10. Changing or swapping the model

| Goal | Change | Then |
|---|---|---|
| Use a different chat model | Set `AZURE_COMPLETION_MODEL` to another deployment | Restart the app and the verification agent, then run the live scenarios; behaviour and token use can change |
| Use a different embedding model | Set `AZURE_OPENAI_EMBEDDING_DEPLOYMENT` | **Rebuild the rules index** (`scripts/index_scheme_rules.py --force`): vectors from different models cannot be compared |
| Reduce cost or latency | Shorten the system prompt; give the assistant fewer, tighter tool descriptions; use a smaller model for the verification agent (it only forwards a result); consider prompt caching with a provider that offers it | Re-run `scripts/measure_model_usage.py` and the live scenarios to confirm quality held |
| Use a model on another platform | Point `AZURE_OPENAI_ENDPOINT` at any OpenAI-compatible endpoint, or replace `pension/models.py` with another Strands model provider | Re-run all checks |

Because the safety rules live in code, a model change should not weaken them; it can only change how well the assistant
understands requests and how many steps it needs.

## 11. Limits of this document

- Token and cycle figures are from two runs of one scenario on one deployment; other scenarios (for example the guidance
  question) use far fewer cycles, and a different model will differ.
- The verification agent's and the embedding calls are not included in the figures.
- No prices are given, and no claims are made about a specific model's quality, because the deployment behind
  `AZURE_COMPLETION_MODEL` is whatever you configured.
- "The model has behaved correctly in the live runs" means the checks in the scripts above, which are outcomes, not a
  statistical evaluation. A larger evaluation set is listed as a production next step.
