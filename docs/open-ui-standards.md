# Open UI standards for agentic applications

How an agent talks to a **user interface**: streaming its progress, asking for approval, rendering forms and widgets,
and sharing state, without every team inventing a private protocol.

> **Reliability tags.** **[verified Dec 2026]** = checked against official docs or announcements while writing.
> **[single source]** = one source only. **[background]** = my own knowledge, not re-checked.
> These standards are young and several are still changing: **check the version and the spec repository before building.**

## Contents

1. [Why open UI standards](#1-why-open-ui-standards)
2. [The landscape: four different problems](#2-the-landscape-four-different-problems)
3. [AG-UI: the event stream between agent and app](#3-ag-ui-the-event-stream-between-agent-and-app)
4. [A2UI: declarative UI that agents can describe safely](#4-a2ui-declarative-ui-that-agents-can-describe-safely)
5. [MCP Apps: interactive UI delivered by tools](#5-mcp-apps-interactive-ui-delivered-by-tools)
6. [Other standards and kits](#6-other-standards-and-kits)
7. [Comparison](#7-comparison)
8. [How the pieces combine](#8-how-the-pieces-combine)
9. [Human-in-the-loop with these standards](#9-human-in-the-loop-with-these-standards)
10. [Security and quality considerations](#10-security-and-quality-considerations)
11. [Choosing](#11-choosing)
12. [Applying this to a Streamlit project like this one](#12-applying-this-to-a-streamlit-project-like-this-one)
13. [Build exercise](#13-build-exercise)
14. [Sources](#sources)

---

## 1. Why open UI standards

A chat window that prints tokens is easy. Enterprise agents need more:

- **Live progress**: tokens, tool calls, plans, sub-agent activity, errors
- **Human approval**: pause a run, show exactly what is about to happen, resume after the answer
- **Rich interaction**: forms, tables, charts, confirmations, file pickers (not just text)
- **Shared state**: the agent and the app both read and update the same data (a draft, a cart, a document)
- **Portability**: change the agent framework or the front end without rewriting the other

Without a standard, each framework streams events in its own format and each front end needs custom glue. A standard
means **any compliant agent can drive any compliant UI**, the same benefit MCP gave to tools and A2A to agents.

## 2. The landscape: four different problems

"Open UI standard" covers several *different* layers. Confusing them is the most common mistake.

```mermaid
flowchart LR
    subgraph Agent side
        AG[Agent]
        TL["MCP tool<br/>with UI"]
    end
    subgraph Wire
        AGUI["AG-UI<br/>event stream"]
    end
    subgraph Front end
        APP[Web / mobile app]
        R["Renderer<br/>(A2UI catalog)"]
        IF["Sandboxed iframe<br/>(MCP Apps)"]
    end

    AG -- "events: text, tools,<br/>state, interrupts" --> AGUI --> APP
    AG -- "declarative UI description<br/>(A2UI)" --> AGUI
    APP --> R
    TL -- "ui:// resource" --> IF
    APP --> IF
```

| Problem | Question it answers | Standards |
|---|---|---|
| **A. Transport / events** | How does the agent stream what it is doing to the app, and how does the user's input come back? | **AG-UI** (also, from my background knowledge, the Vercel AI SDK's UI message stream) |
| **B. Declarative UI description** | How can an agent say "show a form with these fields" **without sending executable code**? | **A2UI** (Google), **Open-JSON-UI** |
| **C. UI shipped with a tool** | How does a tool return an interactive component (chart, picker) that the host renders? | **MCP Apps** (extension of MCP), OpenAI Apps SDK (built on it) |
| **D. Editor to agent** | How does a code editor drive a coding agent? | **Agent Client Protocol (ACP)** |

CopilotKit describes a **control spectrum** for generative UI **[verified: from earlier research]**:

| Level | Who controls the UI | Typical standard |
|---|---|---|
| **Controlled** | You pre-build components; the agent chooses which to show | AG-UI plus your components |
| **Declarative** | The agent describes UI in a constrained spec; the app renders it from trusted components | A2UI, Open-JSON-UI |
| **Open-ended** | The tool supplies its own UI (HTML) | MCP Apps, custom UIs |

More freedom for the agent means more power and **more risk**; more control means safer, more consistent UX.

## 3. AG-UI: the event stream between agent and app

**[verified Dec 2026]** (official docs at docs.ag-ui.com) AG-UI is "an open, lightweight, event-based protocol that
standardizes how AI agents connect to user-facing applications": a bidirectional link between a frontend and any
agentic backend. It builds on web foundations (HTTP, with SSE/WebSocket-style streaming). It was created by
**CopilotKit** and is **vendor-driven**, so evaluate its governance and roadmap independently.

### How it fits with MCP and A2A

| Protocol | Connects |
|---|---|
| MCP | Agent to **tools and data** |
| A2A | Agent to **other agents** |
| **AG-UI** | Agent to **the user interface** |
| A2UI | A **UI description format** that can ride on AG-UI (or A2A) |

### Events

The official docs group events into categories (names as written in the docs):

| Category | Events |
|---|---|
| **Lifecycle** | `RunStarted`, `RunFinished`, `RunError`, `StepStarted`, `StepFinished` |
| **Text message** | `TextMessageStart`, `TextMessageContent`, `TextMessageEnd`, `TextMessageChunk` |
| **Tool call** | `ToolCallStart`, `ToolCallArgs`, `ToolCallEnd`, `ToolCallResult`, `ToolCallChunk` |
| **State** | `StateSnapshot`, `StateDelta`, `MessagesSnapshot` |
| **Activity** | `ActivitySnapshot`, `ActivityDelta` |
| **Sub-agent** | `SubagentStarted`, `SubagentFinished`, `SubagentError` |
| **Reasoning** | `ReasoningStart`, `ReasoningMessageStart/Content/End/Chunk`, `ReasoningEnd`, `ReasoningEncryptedValue` |
| **Other** | `Raw`, `Custom`, and a draft `MetaEvent` (proposed, not finalised) |

(The older `THINKING_*` events are deprecated in favour of `REASONING_*`. Some sources and SDKs show names in
`UPPER_SNAKE_CASE` such as `RUN_STARTED`; the docs write `RunStarted`.)

### The run lifecycle

1. The client sends the conversation and state to the agent endpoint (a **run**).
2. The agent streams `RunStarted`, then a mix of text, tool-call, state and activity events, optionally grouped in steps.
3. The run ends with `RunFinished` (success or interrupt) or `RunError` (failure; nothing more happens in that run).

### Streaming a tool call

`ToolCallStart` (tool name and id) then `ToolCallArgs` fragments (concatenate the `delta` parts) then `ToolCallEnd`
then `ToolCallResult` (the output as one unit). `ToolCallChunk` is shorthand that expands to the first three. This
lets a UI show "calling *refund* with amount=…" **as the arguments arrive**, which matters for approval UIs.

### Shared state: snapshot plus delta

- `StateSnapshot`: the full state; the client **replaces** its copy.
- `StateDelta`: **JSON Patch (RFC 6902)** operations the client applies in order; if it detects inconsistency it asks
  for a fresh snapshot.
- `MessagesSnapshot`: the full transcript, useful for initialisation and recovery after a disconnect.

This is how an agent and an app co-edit a draft or a plan without resending everything.

### Interrupts (human-in-the-loop)

**[verified Dec 2026]** `RunFinished` carries an optional **`outcome`**:

- omitted: normal completion (older producers)
- `{ type: "success" }`: finished normally
- `{ type: "interrupt", interrupts: [...] }`: **the run paused for human input**

To **resume**, the client starts a **new run** whose input includes a **`resume`** array that answers every open
interrupt. For sub-agents, `SubagentFinished` can report a `suspended` outcome pointing at the run-level interrupts.
The docs link to a separate Interrupts page for the full contract: read it before implementing.

Notice what this implies: **a pause is the end of a run, and a resume is a new run.** The agent runtime therefore has
to be able to continue from persisted state (checkpoints), as in LangGraph's `interrupt()` pattern, which is why durable
execution and HITL go together.

### Who supports it

**[verified Dec 2026]** per the AG-UI docs: partners **LangChain** and **CrewAI**; first-party integrations include
**Microsoft Agent Framework, Google ADK, AWS Strands Agents, AWS Bedrock AgentCore, Mastra, Pydantic AI, Agno,
LlamaIndex, AG2**; community integrations include the Claude Agent SDK, OpenAI Agents SDK and Cloudflare Agents. Client
libraries exist for React and other front ends through CopilotKit. (Status is listed per integration, with some "in
progress": check the matrix.) Strands and AgentCore both appearing here means the AWS stack from this repository's
documentation can drive an AG-UI front end.

**Limits to know:** the docs list some building blocks as "today and upcoming" without saying which is which, give no
single spec version number on that page, and the project is vendor-led. Treat event details as **moving**.

## 4. A2UI: declarative UI that agents can describe safely

**[verified Dec 2026]** (Google Developers Blog and the GitHub README) **A2UI** (Agent-to-User Interface) is an open
Google project: "a format optimized for representing updatable agent-generated UIs" plus renderers. The agent sends a
**declarative JSON description**; the client renders it **with its own trusted components** from a predefined catalog.

Key properties:

- **Declarative data, not executable code**: this is the security argument. The agent cannot inject scripts; it can only
  pick from components the app already trusts.
- **Native look and feel**: the app renders with its own design system, so the result is consistent and accessible.
- **Transport-agnostic**: it is compatible with **A2A** and **AG-UI** (AG-UI carries it; they are complementary, per the
  AG-UI docs).
- **Hosts**: web and Flutter per the README; a social post about the 1.0 announcement also lists React, Angular, Lit,
  Flutter and SwiftUI renderers **[single source]**.
- **Licence**: Apache 2.0 (GitHub).

**Status conflict, so check before using:** Google's blog announced **A2UI 1.0** as the first stable version (dated
11 November 2026, adding bidirectional function calls and accessibility support), while the GitHub README still said the
current production release was **v0.9.1**. The README may be out of date. The 1.0 post also mentions **A2UI Express**, a
compact notation said to describe the same UI in about three times fewer output tokens than JSON **[single source]**.

**Open-JSON-UI** is a related declarative schema: CopilotKit describes it as an open standardisation of OpenAI's internal
declarative generative-UI schema, supported alongside A2UI through AG-UI **[single source: CopilotKit docs, no OpenAI
primary source found]**.

**When declarative UI wins:** forms, approval cards, tables, simple charts, confirmations: anything where the *shape* of
the interface varies by situation but the *components* can be fixed. It is also **cheap to audit** (the whole UI is data
you can log).

## 5. MCP Apps: interactive UI delivered by tools

**[verified Dec 2026]** (MCP blog and **SEP-1865**) **MCP Apps** is an official extension to MCP that lets a tool return
an **interactive user interface**: a chart, a picker, a form, a dashboard.

How it works:

1. A server declares a UI resource with the **`ui://`** URI scheme (an HTML bundle).
2. A **tool's metadata points to that resource**.
3. When the tool is used, the **host** fetches the resource and renders it in a **sandboxed iframe**.
4. The UI talks to the host over a **loggable JSON-RPC** channel (for example, to call tools or update the model's
   context).

Properties:

- **Security**: sandboxed iframes with restricted permissions, and a deny-by-default content-security policy reported by
  one source. All UI-to-host communication is auditable.
- **Opt-in negotiation**: client and server must negotiate it through the extension capability
  (extension ID `io.modelcontextprotocol/ui`). A UI-enabled tool should **also return meaningful text** for hosts that
  did not negotiate the extension (graceful degradation).
- **Lineage**: it builds on **MCP-UI** and the **OpenAI Apps SDK**, and was authored by MCP core maintainers at OpenAI
  and Anthropic together with the MCP-UI creators.
- **Status**: the SEP was marked **Stable (2026-01-26)**. A secondary source claims it was folded into the 2026-07-28
  core spec; I could not confirm that **[single source]**: read the MCP changelog.
- **Real-world friction**: a developer reported that a tool call succeeded but no UI rendered in Claude Desktop or
  claude.ai. **Host support varies**, so test in each target host.
- **SDKs**: the `ext-apps` repository and a Python SDK `Apps` extension class.

**OpenAI Apps SDK:** OpenAI's documentation says ChatGPT implements the open **MCP Apps** standard, recommends using the
standard fields and `ui/*` bridge by default, keeps OpenAI-specific extras under `window.openai`, and says Apps SDK
support will not be deprecated **[verified]**. (Older Apps SDK examples link widgets to tools via
`_meta.openai/outputTemplate`.) **ChatKit** is a separate OpenAI product: a batteries-included chat UI toolkit.

**When MCP Apps wins:** the UI belongs **to the tool**, written once by the tool's author and reused in every
MCP-capable host (an "approval dashboard" tool, a data explorer). It is **open-ended**: the UI is code, so rely on the
sandbox and review third-party servers carefully.

## 6. Other standards and kits

| Item | What it is | Notes |
|---|---|---|
| **Agent Client Protocol (ACP)** | Open standard between **code editors and coding agents**: JSON-RPC 2.0 over stdin/stdout, the editor spawns the agent as a subprocess | Published by Zed (August 2025); Google's Gemini CLI was the first integration; JetBrains and Codex later; SDKs in TypeScript, Python, Rust, Kotlin, Java; Apache 2.0 **[verified]**. Not to be confused with IBM's *Agent Communication Protocol*, an agent-to-agent protocol that overlaps with A2A |
| **Vercel AI SDK UI message stream** | Streaming message/part format used by the AI SDK's React hooks | **[background]** Widely used de facto format for chat UIs; verify the current protocol spec |
| **CopilotKit** | React framework built on AG-UI; components as tools; supports A2UI and Open-JSON-UI | Vendor-led **[verified]** |
| **assistant-ui, Vercel AI Elements, ChatKit** | Component libraries for chat UIs | **[background / partly verified]** Libraries, not protocols |
| **Governance** | The MCP project sits under the **Agentic AI Foundation** (Linux Foundation) | **[verified for MCP]**. I did not find confirmation of which foundation governs AG-UI or A2UI |

## 7. Comparison

| | **AG-UI** | **A2UI** | **MCP Apps** | **ACP** |
|---|---|---|---|---|
| **Layer** | Event stream agent ↔ app | Declarative UI format | UI delivered by a tool | Editor ↔ coding agent |
| **Who defines the UI** | Your app (it renders events) | The agent (from a trusted catalog) | The tool author (HTML) | The editor |
| **Executable code in the UI?** | No (events/data) | **No** (data only) | **Yes**, in a sandboxed iframe | No |
| **Security model** | Your app's trust boundary | Component catalog | Iframe sandbox, CSP, auditable JSON-RPC | Process boundary |
| **HITL support** | **Interrupt/resume** built in | Forms/confirmations as UI | Interactive widgets, host mediated | Permission requests |
| **Shared state** | Snapshot + JSON Patch | Updatable surfaces | Via host messaging | n/a |
| **Maturity** | Active, vendor-led, evolving | 1.0 announced Nov 2026 (README lagging) | Stable SEP (Jan 2026), uneven host support | Established for editors |
| **Best for** | Streaming agent UX, approvals, state sync | Safe, consistent generated forms/cards | Reusable rich tool UIs | Coding-agent integration |

## 8. How the pieces combine

They are mostly **complementary, not competing**:

- **AG-UI** is the *pipe*: streaming, tool-call display, state sync, interrupts.
- **A2UI** is a *payload* that can travel through that pipe: the declarative description of a form or card.
- **MCP Apps** is a *tool-side widget* for UI that belongs to a tool and runs in a sandbox.
- **MCP** supplies tools; **A2A** connects agents.

```mermaid
sequenceDiagram
    actor U as User
    participant FE as Front end<br/>(AG-UI client + A2UI renderer)
    participant AG as Agent runtime
    participant T as MCP tool server

    U->>FE: "Refund order 123"
    FE->>AG: run (messages + state)
    AG-->>FE: RunStarted
    AG-->>FE: TextMessage… ("Checking the order")
    AG->>T: MCP tool call: get_order
    T-->>AG: order data
    AG-->>FE: StateDelta (order summary)
    AG-->>FE: A2UI approval card<br/>(amount, customer, "Approve / Edit / Reject")
    AG-->>FE: RunFinished (outcome: interrupt)
    U->>FE: edits amount, approves
    FE->>AG: new run with resume[] answering the interrupt
    AG->>T: MCP tool call: refund(amount)
    T-->>AG: result
    AG-->>FE: ToolCallResult, TextMessage… ("Done"), RunFinished (success)
```

## 9. Human-in-the-loop with these standards

A good approval flow uses the standards like this:

| Step | Standard | What it does |
|---|---|---|
| Show the plan and progress | AG-UI `Step*`, `Activity*`, `StateDelta` | Live visibility |
| Show the risky action **with exact arguments** | AG-UI `ToolCall*` streaming | The user sees what will be executed |
| Ask for a decision | **AG-UI interrupt** (`RunFinished` outcome `interrupt`) + an A2UI card or your own component | Pause with state preserved |
| Capture edits | UI component returns values in the resume payload | Edit-and-approve |
| Resume | New run with `resume[]` | Continues from a persisted checkpoint |
| Audit | Log the interrupt, the human's decision, the identity | Compliance trail |

Implementation requirement on the **agent side**: persistence. The paused run must be resumable after minutes or days,
so use a framework checkpointer (LangGraph, Strands, Microsoft Agent Framework) or a durable workflow engine. See
`agentic-ai-learning-guide.md`, section 8.

## 10. Security and quality considerations

| Risk | Mitigation |
|---|---|
| **Agent-generated UI as an attack path** (XSS, clickjacking, deceptive prompts) | Prefer **declarative** UI from a trusted component catalog (A2UI); treat HTML from tools as untrusted; sandbox iframes; strict CSP |
| **Approval UI that lies** (shows a summary, executes something else) | Render approval from the **actual tool arguments** (AG-UI `ToolCall*`), not from model prose; show diffs; sign or hash the approved payload |
| **Prompt injection via UI content** | Text shown in UI and fed back into context is untrusted; keep instructions and data separate |
| **State tampering** | Validate `StateDelta` and client-originated state on the server; do not let the client set privileged fields |
| **Identity** | The user's identity must travel with resume requests; authenticate the AG-UI endpoint; bind interrupts to the user and run |
| **Replay / double-approval** | Interrupt IDs are single-use; make resumed actions idempotent |
| **Accessibility** | Use the app's accessible components; A2UI 1.0 reports accessibility support; test keyboard and screen-reader use |
| **Data leakage in streams** | Redact secrets and personal data from events and logs; mind what `Raw` and `Custom` events carry |
| **Version drift** | Pin SDK versions; test against the spec changelog; plan for event renames (as with `THINKING_*` to `REASONING_*`) |
| **Inconsistent host support (MCP Apps)** | Always return useful text fallback; test per host |

Add these to the evaluation suite: a UI-level test that the approval card shows the same arguments the tool executes.

## 11. Choosing

| If you need... | Use |
|---|---|
| A production web UI with streaming, tool-call display and approvals | **AG-UI** (with CopilotKit or your own client) |
| Agents to generate forms and cards safely | **A2UI** (declarative) over AG-UI |
| A tool that ships its own reusable interactive UI to many hosts | **MCP Apps** |
| Your agent to appear inside an editor | **ACP** |
| A quick internal prototype | Your framework's built-in UI or Streamlit/Chainlit/Gradio |
| Maximum portability | Standardise the **boundaries**: tools on MCP, agents on A2A, UI events on AG-UI, telemetry on OpenTelemetry |

Questions before adopting any of them:

1. Which version, and what is the stability promise?
2. Who governs it, and is it vendor-led?
3. Does my agent framework have a maintained integration (check the matrix)?
4. How does it handle interrupts, resume and state?
5. What is the security model, and who reviews third-party UI?
6. What happens on hosts that do not support it (fallback)?

## 12. Applying this to a Streamlit project like this one

Streamlit and these standards **can** be combined, but not with a drop-in component. This section is my assessment from
the research below; I have **not built or tested** these options.

### What exists today

- **No Streamlit client for AG-UI.** I found no official or community one. The `ag-ui-protocol` Python package provides
  typed events and encoding utilities (`ag_ui.core`, `ag_ui.encoder`), and the examples I found are server-side
  (for example Pydantic AI's `run_ag_ui()`, which returns a stream of encoded events). I found no Python example that
  posts a `RunAgentInput` and reads the stream back, so read the Python SDK reference at docs.ag-ui.com/sdk/python
  before writing one **[verified: absence found; not exhaustive]**.
- **A server path exists for the AWS stack.** AWS documents an AG-UI endpoint on AgentCore Runtime using the
  **`ag-ui-strands`** package: wrap a Strands agent, expose it from **FastAPI** (for example a POST route at
  `/invocations`), and Strands streaming events are converted to AG-UI server-sent events. A November 2026 post lists
  `ag-ui-strands` 0.3.0 with `strands-agents` 1.64.0, useful for pinning. AWS-hosted deployments often need IAM SigV4 or
  a custom auth header **[verified, mostly AWS and partner posts]**.
- **Streamlit custom components v2.** Registered with `st.components.v2.component(...)`, with **bidirectional
  communication** between Python and JavaScript (state values and one-time triggers read from `st.session_state`) and a
  documented React + TypeScript template (`@streamlit/component-v2-lib`). v2 drops the iframe isolation of v1 and is the
  recommended approach. I could not confirm the release in which it became stable **[verified]**.

### Three ways to combine them

| Option | How it works | Fit |
|---|---|---|
| **A. Streamlit as a Python AG-UI client** | The agent runs behind an AG-UI endpoint (FastAPI + `ag-ui-strands`). Streamlit posts the run request, reads the event stream, and maps events to widgets: `TextMessage*` to `st.write_stream`, `ToolCall*` to a status box showing the arguments as they arrive, `StateDelta` to updated session state, and an **interrupt** to approve / edit / reject buttons. Resume by posting a **new run** with the `resume` array | **Best fit for this project.** All Python, keeps agent and UI decoupled |
| **B. A small A2UI-style renderer in Python** | The agent sends declarative JSON (A2UI or a simplified catalogue). A Python function maps trusted component types (text, fields, buttons, tables) to Streamlit widgets and returns the user's input | Good for approval cards and forms. You write the renderer yourself: the official A2UI renderers target web and Flutter (and others, per a single source), not Streamlit |
| **C. Embed a web UI as a v2 component** | Wrap a React, CopilotKit or A2UI web renderer in a Streamlit component and exchange data over the bidirectional channel | Most native AG-UI/A2UI experience, but it adds a JavaScript build and bypasses most of Streamlit. If you go this far, a plain React front end is usually cleaner |

**MCP Apps is the hard one in Streamlit.** Hosting a tool's `ui://` widget means building the *host* side: a sandboxed
iframe plus the JSON-RPC bridge to the tool. Streamlit's HTML embedding does not give you that two-way bridge easily, so
I would not attempt it here; use a web front end that already implements an MCP Apps host.

### Limits of option A

- **Rerun model.** Streamlit re-executes the script on every interaction. Reading a long event stream and holding a
  paused run across button clicks needs careful use of `st.session_state` (store the pending interrupt and run IDs, and
  re-render from state rather than from the live stream).
- **Resumable agent required.** A pause ends a run and a resume is a new run, so the agent runtime must continue from
  **persisted state** (checkpointer or durable workflow). Without that, the approval gate only works while the server
  process stays alive.
- **Unverified client contract.** I have not verified the exact request body and resume payload a Python client must
  send. Read the official SDK reference and Interrupts page first, then capture a real stream with `curl` and build the
  client against it.
- **Security.** Authenticate the endpoint, bind interrupts to the user and run, and render the approval card from the
  actual tool-call arguments (see section 10).

### Suggested architecture

```mermaid
flowchart LR
    subgraph Streamlit["Streamlit app (ui/ only)"]
        P[Page: chat + approval card]
        C["AG-UI client<br/>(events to widgets)"]
        R["Mini A2UI renderer<br/>(JSON to st widgets)"]
    end
    subgraph Backend["Agent backend (FastAPI)"]
        E["AG-UI endpoint<br/>ag-ui-strands"]
        AG[Strands agent + tools]
        CK[(Checkpoints)]
    end
    MCP[MCP tool servers]

    P --> C
    C -- "POST run (messages, state, resume)" --> E
    E -- "SSE events" --> C
    C --> R --> P
    E --> AG --> MCP
    AG <--> CK
```

- **Layering fit:** the repository's separation (thin UI pages, services without Streamlit imports) is what makes this
  cheap. `RagService` and the agent tools do not change. The agent moves behind the endpoint, and `ui/` gains an AG-UI
  client.
- **Production path:** when Streamlit's rerun model becomes the limit, replace `ui/` with a React front end
  (CopilotKit or another AG-UI client); the backend stays the same.
- **Prototype shortcut inside Streamlit alone:** approval can be approximated with `st.session_state`, a pending-action
  object and approve/reject buttons, with the tool wrapper pausing until a decision is stored. A useful learning step,
  **not** a durable production design.

## 13. Build exercise

A good project for the HITL month of the 12-month plan:

1. Build a small agent with **one risky write tool** (for example `refund_order`) and one read tool.
2. Add an **approval gate**: the tool call does not run until a human decides (framework interrupt plus a checkpointer).
3. Expose the agent through an **AG-UI endpoint**; log the raw event stream and read it.
4. Build a minimal front end that renders `TextMessage*` streams, shows `ToolCall*` arguments as they arrive, and
   handles a `RunFinished` interrupt by showing **approve / edit / reject**.
5. Resume with a **new run carrying `resume`**, and verify the process still works after you **kill and restart** the
   backend while it waits.
6. Replace your hand-built card with an **A2UI** form and compare effort and consistency.
7. Wrap a read-only dashboard as an **MCP Apps** tool and test it in two MCP hosts.
8. Add tests: the approval card matches the executed arguments; an expired or replayed approval is rejected.

## Sources

Checked while writing (December 2026):

- AG-UI: [Introduction](https://docs.ag-ui.com/introduction.md), [Events](https://docs.ag-ui.com/concepts/events.md),
  [GitHub](https://github.com/ag-ui-protocol/ag-ui),
  [AWS: generative UI on AgentCore with AG-UI](https://aws.amazon.com/blogs/machine-learning/build-generative-ui-for-ai-agents-on-amazon-bedrock-agentcore-with-the-ag-ui-protocol/)
- A2UI: [Introducing A2UI](https://developers.googleblog.com/en/introducing-a2ui-an-open-project-for-agent-driven-interfaces/),
  [A2UI 1.0](https://developers.googleblog.com/en/a2ui-1-0-generative-ui),
  [GitHub](https://github.com/google/A2UI)
- Open-JSON-UI: [CopilotKit docs](https://docs.copilotkit.ai/ag2/generative-ui/open-json-ui)
- MCP Apps: [SEP-1865](https://modelcontextprotocol.io/seps/1865-mcp-apps-interactive-user-interfaces-for-mcp),
  [MCP Apps announcement](https://blog.modelcontextprotocol.io/posts/2025-11-21-mcp-apps/),
  [specification](https://raw.githubusercontent.com/modelcontextprotocol/ext-apps/main/specification/2026-01-26/apps.mdx),
  [ext-apps repository](https://github.com/modelcontextprotocol/ext-apps),
  [host rendering bug report](https://github.com/modelcontextprotocol/ext-apps/issues/671)
- OpenAI: [Apps SDK, MCP Apps in ChatGPT](https://developers.openai.com/apps-sdk/mcp-apps-in-chatgpt),
  [Apps SDK reference](https://developers.openai.com/apps-sdk/reference),
  [ChatKit](https://github.com/openai/chatkit-js)
- Streamlit and AG-UI on AWS: [Streamlit custom components v2](https://docs.streamlit.io/develop/concepts/custom-components/components-v2),
  [bidirectional communication](https://docs.streamlit.io/develop/concepts/custom-components/components-v2/communicate.md),
  [Deploy AG-UI servers in AgentCore Runtime](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/runtime-agui.html),
  [AG-UI Python SDK types](https://docs.ag-ui.com/sdk/python/core/types),
  [AG-UI: a practical look (AWS Builder Center)](https://builder.aws.com/content/3Bi9i40bG41aMJD8mDW6W0EBHLe/ag-ui-a-practical-look-at-the-agent-to-user-protocol),
  [Wiring AWS Strands to CopilotKit](https://unpkg.com/@copilotkit/runtime@1.59.1/skills/runtime/references/wiring-aws-strands.md)
- ACP: [Agent Client Protocol (Zed)](https://zed.dev/acp),
  [Zed: bring your own agent](https://zed.dev/blog/bring-your-own-agent-to-zed),
  [The Register on Google and Zed ACP](https://www.theregister.com/2025/08/28/google_zed_acp/)

Items tagged **[background]** or **[single source]** were not independently confirmed. Release dates and statuses
conflict between some sources (notably A2UI 1.0 vs the README, and whether MCP Apps was folded into the 2026-07-28
core spec): check the official repositories.
