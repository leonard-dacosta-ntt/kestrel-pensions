# Enterprise Agentic AI: A Learning Guide

A self-study map of the space: what to learn, in what order, why each piece matters, and where to learn it.
It is about agentic applications and **networks of agents** in general. It is not specific to this repository.

> **Reliability note.** This field moves in months. Facts marked **[verified Dec 2026]** were checked against
> current sources while writing this guide (links in [Sources](#sources)). Everything else is background knowledge:
> check it against the official docs before relying on exact API names, versions or course contents.

## Contents

1. [The big picture](#1-the-big-picture)
2. [Learning path](#2-learning-path)
3. [Foundations: workflows vs agents](#3-foundations-workflows-vs-agents)
4. [Agent frameworks](#4-agent-frameworks-strands-langchain-langgraph-and-others)
5. [MCP: connecting agents to tools and data](#5-mcp-model-context-protocol)
6. [A2A: agents talking to agents](#6-a2a-the-agent2agent-protocol)
7. [Agent registries and discovery](#7-agent-registries-and-discovery)
8. [Human-in-the-loop (HITL) and agent UX](#8-human-in-the-loop-hitl-and-agent-ux)
9. [Evaluation and test harnesses](#9-evaluation-and-test-harnesses)
10. [Security, identity and governance](#10-security-identity-and-governance)
11. [Everything else you will need](#11-everything-else-you-will-need)
12. [Reference architecture](#12-reference-architecture-for-an-enterprise-agent-platform)
13. [Books](#13-books)
14. [Courses and free resources](#14-courses-and-free-resources)
15. [Projects to build](#15-projects-to-build-in-order)
16. [Gaps beyond the technology](#16-gaps-beyond-the-technology)
17. [A 12-month plan (2027)](#17-a-12-month-plan-january-to-december-2027)
18. [Glossary](#18-glossary)
19. [Sources](#sources)

---

## 1. The big picture

An **agent** is an LLM that runs in a loop: it decides what to do, calls **tools**, observes the results and repeats
until the task is done. An **agentic application** wraps that loop with everything an enterprise needs: connections to
data and systems, memory, guardrails, human oversight, evaluation, observability and governance.

The space is converging on a layered stack, with open protocols between the layers:

```mermaid
flowchart TB
    U["Users / applications"]
    UX["Agent UX layer<br/>chat, approvals, generative UI<br/><i>AG-UI, A2UI, MCP Apps</i>"]
    ORCH["Agent runtime & orchestration<br/><i>Strands, LangGraph, LangChain, ADK, Agent Framework, ...</i>"]
    A2A["Agent-to-agent layer<br/><i>A2A protocol, Agent Cards</i>"]
    MCP["Tool & data layer<br/><i>MCP servers</i>"]
    REG["Registries & governance<br/><i>MCP Registry, agent registries, identity</i>"]
    OBS["Cross-cutting: evaluation, observability, guardrails, security, cost"]
    SYS[("Enterprise systems<br/>databases, APIs, SaaS, files")]

    U --> UX --> ORCH
    ORCH <--> A2A
    ORCH --> MCP --> SYS
    REG -.discovers.-> A2A
    REG -.discovers.-> MCP
    OBS -.-> ORCH
    OBS -.-> MCP
    OBS -.-> A2A
```

For the layers underneath the agent (**inference** and **model**), and how each cloud offers them, see
[agentic-ai-stack-layers.md](agentic-ai-stack-layers.md).

A useful one-line mental model:

| Protocol | Connects | Analogy |
|---|---|---|
| **MCP** | an agent to **tools and data** | USB-C for tools |
| **A2A** | an agent to **other agents** | HTTP between services |
| **AG-UI** | an agent to **the user interface** | a live event feed to the front end |

## 2. Learning path

A sensible order. Each step builds on the previous one, and each ends with something you can build.

| Stage | Learn | Build |
|---|---|---|
| **0. LLM application basics** | Prompting, structured output, embeddings, RAG | A RAG chatbot over your documents |
| **1. Single agent** | Tool calling, the agent loop, memory, a framework (Strands or LangChain) | An agent with 2 to 3 tools |
| **2. MCP** | Write an MCP server; consume one from an agent; auth | Expose your internal API as an MCP server |
| **3. Workflows and graphs** | LangGraph state, nodes, edges, checkpoints, durable execution | A multi-step workflow with branches and retries |
| **4. HITL** | Interrupts, approvals, edit-and-resume, escalation | An agent that asks before any write action |
| **5. Evaluation** | Datasets, trajectory evals, LLM-as-judge, regression gates in CI | An eval suite that blocks a bad prompt change |
| **6. Multi-agent and A2A** | Orchestrator, graph, swarm, agents-as-tools, A2A client and server | Two agents from different frameworks collaborating |
| **7. Platform concerns** | Registry, identity, guardrails, observability, cost | A governed internal agent catalogue |

Rule of thumb: **do not skip 5 (evaluation) to get to 6 (multi-agent).** Multi-agent systems multiply failure modes, and
without evaluation you cannot tell whether a change helped.

## 3. Foundations: workflows vs agents

The most important design question: **does the path need to be decided by the model, or can you write it down?**

| | Workflow | Agent |
|---|---|---|
| Control flow | Written by you in code | Chosen by the LLM at run time |
| Predictability | High | Lower |
| Cost / latency | Lower | Higher (many LLM calls) |
| Best for | Known steps, compliance-critical processes | Open-ended tasks, unclear steps |

Common **workflow patterns** (all can be combined with agents): prompt chaining, routing, parallelisation,
orchestrator-workers, evaluator-optimiser. Anthropic's article *Building effective agents* is the clearest short
introduction (background knowledge: search for the title).

Guidance that holds up in practice:

- **Start with the simplest thing** (one prompt, then a workflow). Add agency only where the task needs it.
- **Prefer fewer, well-described tools.** Tool names and docstrings are prompts.
- **Keep the model in a box**: least-privilege tools, bounded loops (max steps), budgets, timeouts.
- **Context engineering** (what goes into the context window, when, and in what form) matters more than clever prompts.

## 4. Agent frameworks: Strands, LangChain, LangGraph and others

You need to understand the *concepts* well enough that switching framework is a weekend, not a rewrite.

### Concepts every framework shares

- **Model provider** abstraction (OpenAI, Bedrock, Anthropic, Azure, local)
- **Tools** (functions, MCP servers, other agents)
- **The loop** (model, tool call, result, model, ... answer)
- **State / memory** (conversation, long-term, shared state in multi-agent systems)
- **Orchestration** (single agent, workflow/graph, swarm, hierarchy)
- **Persistence and resume** (checkpoints)
- **Tracing hooks** (OpenTelemetry)

### Strands Agents (AWS, open source)

Model-driven and minimal: you give the agent a model, a prompt and tools; the model plans. **[verified Dec 2026]**
Strands 1.0 added production-oriented multi-agent orchestration with three composable patterns, and they nest (for
example a swarm inside a graph node):

- **Agents-as-tools**: an orchestrator calls specialist agents like functions.
- **Graph**: a deterministic DAG of agents with edges; good for known pipelines.
- **Swarm**: agents decide among themselves who handles the next step; the LLM picks the path.

It has native MCP support, an A2A server and client, and OpenTelemetry observability. Good choice if you are on AWS or
want a small, readable core. Docs: [strandsagents.com](https://strandsagents.com).

### LangChain and LangGraph

- **LangChain** provides model/tool abstractions and a high-level `create_agent` with *middleware* (for example HITL
  approval, summarisation, guardrails).
- **LangGraph** is the low-level orchestration runtime beneath it: you model the application as a **graph of nodes
  sharing a typed state**, with edges (including conditional ones), **checkpointing** and **interrupts**. Learn this
  even if you use another framework, because it teaches the right vocabulary: state, reducers, super-steps, durable
  execution, time travel, human interrupts. **[verified Dec 2026]** `interrupt()` pauses a run and requires a
  checkpointer; the value supplied on resume becomes `interrupt()`'s return value.

### Other frameworks worth knowing (background knowledge)

| Framework | Notable for |
|---|---|
| Google Agent Development Kit (ADK) | Multi-agent, tight A2A and Google Cloud integration; Python, Java, TypeScript, Go and Kotlin |
| Microsoft Agent Framework (1.0 GA in spring 2026; successor to Semantic Kernel and AutoGen) | .NET and Python, enterprise Azure integration, A2A client |
| OpenAI Agents SDK | Handoffs, guardrails, tracing |
| CrewAI | Role-based "crews" of agents, quick to prototype |
| LlamaIndex | Strong RAG and data-connector heritage |
| Pydantic AI | Type-safe, Pythonic agents |
| Claude Agent SDK | The harness behind Claude Code, as a library |

Cloud-provider frameworks (Strands, Microsoft Agent Framework, ADK, BeeAI) are compared in
[agentic-platform-on-aws.md, section 2](agentic-platform-on-aws.md#2-agent-frameworks-offered-by-the-cloud-providers).

**How to choose:** pick on (1) cloud/ecosystem fit, (2) how much control over flow you need (graph vs model-driven),
(3) persistence and HITL support, (4) observability, (5) community and maintenance. Keep tools in **MCP servers** and
agent boundaries on **A2A** so the framework stays replaceable.

## 5. MCP (Model Context Protocol)

MCP standardises how agents discover and call **tools**, read **resources** (data) and use **prompts** exposed by a
server. One MCP server works with many clients (IDEs, chat apps, your own agents).

### Concepts

- **Host / client / server.** The host app contains MCP clients, each connected to one server.
- **Primitives.** *Tools* (actions), *resources* (read-only context), *prompts* (templates).
- **Transports.** Local (stdio) and remote (HTTP-based, streamable).
- **Auth.** Remote servers use OAuth-based authorisation; getting this right is a large part of enterprise MCP.

### What changed recently **[verified Dec 2026]**

- The current stable spec revision is **2026-07-28**, which followed a 2026-05-29 release candidate. A March/September
  release cadence is planned (next targets 2027-03-30 and 2027-09-28).
- Its headline change is a **stateless core**: no initialise handshake or protocol-level session. Each request carries
  the protocol version and the client capabilities the server needs. This makes servers far easier to scale behind load
  balancers.
- **Roots, Sampling and Logging are deprecated** in that revision.
- It adds an authorisation hardening (validating the `iss` issuer parameter in authorisation responses).
- Governance has moved under the **Agentic AI Foundation** (part of the Linux Foundation).

Because older tutorials describe the stateful, session-based design, **check the spec version a tutorial targets.**

### What to practise

1. Build a small server with an official SDK (Python or TypeScript) exposing 2 tools and 1 resource.
2. Connect it to an agent and to an IDE or chat client.
3. Add OAuth, then per-user permissions, input validation and rate limits.
4. Treat tool *descriptions* as untrusted input when consuming third-party servers (see security).

Resources: [modelcontextprotocol.io](https://modelcontextprotocol.io) (spec, changelog, SDKs) and the MCP blog.

## 6. A2A (the Agent2Agent protocol)

A2A lets **independent agents**, possibly built with different frameworks by different teams or companies, discover each
other, delegate tasks and exchange results without sharing internals. **[verified Dec 2026]**

- Donated to the Linux Foundation (project launched June 2025); **v1.0**, the first stable production-ready version,
  shipped in early 2026, with more than 150 supporting organisations reported in April 2026. Cloud platforms
  (Azure AI Foundry, Copilot Studio, Amazon Bedrock AgentCore) have added support.
- 1.0 introduced multi-protocol support, enterprise multi-tenancy and modernised security flows, with a migration path
  from earlier versions.

### Core ideas

| Concept | Meaning |
|---|---|
| **Agent Card** | A JSON document describing an agent's identity, endpoint, skills and auth. How agents are discovered. |
| **Task** | The unit of work, with a lifecycle (submitted, working, input-required, completed, failed). Supports long-running work. |
| **Message / Artifact** | What is exchanged: conversational turns and produced outputs. |
| **Streaming and push notifications** | For long-running tasks and async updates. |

(Sources disagree on the card's exact well-known path: `agent.json` in older material, `agent-card.json` in newer.
Check the current spec.)

### MCP vs A2A: not competitors

- Use **MCP** when the callee is a **tool or data source** with a defined input and output.
- Use **A2A** when the callee is an **autonomous agent** that may reason, negotiate, ask follow-up questions and take
  a long time.

A common pattern: agents talk to each other over A2A, and each agent talks to its own tools over MCP.

### Design questions for a network of agents

- Who may call whom, and with whose identity (delegation vs impersonation)?
- How do you prevent loops, runaway cost and cascading failures?
- How is context passed (and minimised) across agent boundaries?
- Who is accountable for a result produced by three agents?

## 7. Agent registries and discovery

When you have dozens or hundreds of agents and MCP servers, you need a **catalogue**: what exists, who owns it, what
it can do, how to call it, and whether it is approved.

What a registry typically holds: identity and owner, description and **skills/capabilities**, endpoint and protocol
version, auth requirements, **policy and approval status**, versions, and health.

**[verified Dec 2026]** Examples of the landscape:

- **MCP Registry**: a central "meta-registry" for discovering and publishing MCP servers, based on a versioned manifest
  with namespace verification (GitHub OAuth, DNS). Useful as an upstream source; enterprises often mirror or curate it.
- **A2A Agent Cards**: discovery through well-known URLs, curated catalogues or direct configuration.
- **Cloud agent registries** (for example Google Cloud's Agent Registry, which stores A2A agent cards and supports A2A
  1.0 and 0.3): clients fetch cards from the registry instead of from each agent.
- **Enterprise identity directories** (for example Microsoft Entra Agent ID) that treat agents as managed identities
  with policy and zero-trust integration.
- Academic survey: *Evolution of AI Agent Registry Solutions: Centralized, Enterprise, and Distributed Approaches*
  (arXiv 2508.03095), a good overview of the design space.

Design considerations: central vs federated, **approval workflows** (nothing production-facing without review),
version pinning, deprecation, and tying each entry to an identity so permissions and audit logs follow the agent.

## 8. Human-in-the-loop (HITL) and agent UX

Autonomy without oversight is the main enterprise risk; oversight on every step makes agents useless. HITL design is
about **putting humans at the right points**.

### When to involve a human

- **Irreversible or high-impact actions** (payments, deletes, external emails, production changes)
- **Low confidence or ambiguity** (the agent should ask, not guess)
- **Policy or regulatory requirements** (four-eyes principle, audit)
- **Novel situations** outside tested behaviour

### Core patterns

| Pattern | What happens |
|---|---|
| **Approve / reject** | The agent proposes an action; a human allows or blocks it |
| **Edit and approve** | The human changes the arguments before the action runs |
| **Ask for input** | The agent pauses to request missing information |
| **Review output** | A human checks the final artifact (draft, report) before release |
| **Escalate** | The agent hands the whole task to a human queue |
| **Supervise / take over** | A human watches progress and can interrupt or redirect |
| **Feedback capture** | Corrections become evaluation data and training signal |

### How it works technically

1. The agent reaches a decision point and **pauses**, persisting its full state (a durable **checkpoint**).
2. A request goes to a human through some channel (web UI, Slack, email, ticket).
3. Hours or days later the human responds; the agent **resumes from the checkpoint**.

This is why **durable execution** matters: the process that paused may no longer exist when the answer arrives.
**[verified Dec 2026]** In LangGraph, `interrupt()` plus a persistent checkpointer does exactly this, LangChain's HITL
middleware wraps it for tool calls, and the docs warn against non-deterministic `while True` interrupt loops (use
conditional edges instead). Strands, ADK and others have equivalent mechanisms.

### UX frameworks and protocols

For a deeper treatment (AG-UI events and interrupts, A2UI, MCP Apps, ACP, security and a build exercise) see
[open-ui-standards.md](open-ui-standards.md).

**[verified Dec 2026]**

- **AG-UI** (Agent-User Interaction protocol): an open, event-based protocol streaming an agent's text, tool calls, state
  changes and **interrupt requests** to a front end, with clients for React, Angular and others. Created by CopilotKit;
  adopted in cloud docs (AWS, Microsoft). Vendor-driven, so evaluate independently.
- **CopilotKit**: React framework built around AG-UI; treats UI components as tools so the agent can render forms,
  approval dialogs and widgets in the conversation (**generative UI**).
- **Generative UI spectrum** (CopilotKit's framing): *controlled* (you pre-build components; AG-UI), *declarative*
  (the agent describes UI in a spec such as A2UI or Open-JSON-UI), *open-ended* (the agent supplies the UI itself, for
  example MCP Apps).
- Chat frameworks (Streamlit, Chainlit, Gradio, Vercel AI SDK) offer building blocks, but approval flows usually need
  custom work.

### UX principles

- **Show what the agent is about to do, in plain language, with the exact arguments.** "Send email" is not enough.
- **Make the safe choice easy and reversible.** Provide undo and dry runs.
- **Avoid approval fatigue**: batch low-risk items, auto-approve by policy, request approval only where risk justifies it.
- **Show progress and reasoning at the right level** (plans, tool calls, sources), not raw chain-of-thought.
- **Design for asynchronous approval**: notifications, deep links, expiry and delegation.
- **Cite sources** and make verification one click away.
- **Calibrate trust over time**: start supervised, widen autonomy as evaluation data justifies it.

## 9. Evaluation and test harnesses

Agents are non-deterministic and multi-step, so "it worked when I tried it" is worthless. Evaluation is what turns a
demo into an engineering discipline.

### What to measure

| Level | Question | Examples |
|---|---|---|
| **Output** | Is the final answer right, grounded, safe? | correctness, faithfulness to sources, tone, refusal behaviour |
| **Trajectory** | Did it take a sensible path? | right tools in the right order, no redundant calls, recovered from errors |
| **Tool use** | Were arguments and selections correct? | tool selection accuracy, schema validity |
| **Efficiency** | At what cost? | tokens, latency, number of steps |
| **Safety** | Did it stay within bounds? | prompt-injection resistance, policy violations, data leakage |
| **System** | Does the multi-agent whole work? | each agent can pass its tests while the combination fails |

**[verified Dec 2026]** Sources agree that grading only the output misses agent failures, so trajectory evaluation is
now standard for critical workflows. A recent survey notes that a single LLM-judge verdict over a long trace is prone
to lost-in-the-middle bias, which motivates span-level and step-level scoring.

### Building a test harness

1. **Dataset**: real and synthetic tasks with expected outcomes. Start with 20 to 50 realistic cases; grow from
   production failures.
2. **Scorers**: code checks (exact match, schema, "called tool X"), LLM-as-judge with a rubric, and human review for the
   judge's calibration.
3. **Runner**: executes the agent against the dataset with fixed settings, records full **traces**, repeats runs to
   measure variance.
4. **Environment**: mocked or sandboxed tools so tests are safe, fast and repeatable.
5. **Gates in CI**: block merges and deployments when scores regress; compare against a baseline.
6. **Online evaluation**: sample production traces, score them, feed failures back into the dataset.

### Tools to know

**[verified Dec 2026]** unless noted.

- **DeepEval**: open-source, pytest-style LLM and agent tests.
- **Langfuse**: tracing plus evaluation; recorded tool calls are exposed to code and LLM-judge evaluators.
- **LangChain `agentevals`** and LangSmith: trajectory evaluation and datasets.
- **MLflow**: agent scorers for tool selection, plan quality and efficiency (the source is a vendor comparison).
- **Strands Evals**: evaluation tooling for Strands agents, including expected-tool-sequence checks (documentation
  not retrieved; check it).
- Background knowledge, not checked today: Ragas (RAG metrics), Inspect AI (UK AISI's evaluation framework), Braintrust,
  Arize Phoenix, promptfoo (red-teaming and regression tests), OpenTelemetry GenAI semantic conventions for traces.

Start simple: a spreadsheet of questions, a script that runs the agent, and a few code assertions already beats nothing.

## 10. Security, identity and governance

Agents act, so the threat model is closer to that of a **new employee with credentials** than of a chatbot.

**[verified Dec 2026]** The **OWASP Top 10 for Agentic Applications (2026)**, peer-reviewed with input from 100+ experts,
ranks the main risks for autonomous systems, including **agentic supply-chain vulnerabilities** (tools, plugins,
prompts or models loaded at runtime). Read the full list at genai.owasp.org.

Key threats and mitigations (background knowledge, consistent with the OWASP framing):

| Threat | Mitigation |
|---|---|
| **Prompt injection** (in documents, web pages, tool output, other agents' messages) | Treat all retrieved content as untrusted; separate instructions from data; limit what a compromised agent can do |
| **Tool poisoning / malicious MCP servers** | Vet and pin servers; review tool descriptions; use registries with approval; sandbox |
| **Excessive agency** | Least-privilege tools; scoped, short-lived credentials; human approval for risky actions |
| **Confused deputy / privilege escalation across agents** | Propagate the **end user's** identity and permissions; never let an agent exceed its caller |
| **Data exfiltration** (the "lethal trifecta": private data + untrusted content + external communication) | Break at least one leg of the trifecta; egress controls |
| **Runaway cost or loops** | Step, token and spend budgets; timeouts; circuit breakers |
| **Lack of audit** | Immutable logs of prompts, tool calls, approvals, identities |

Governance topics: agent **identity** (workload identity, OAuth, token exchange), **policy as code**, approval
workflows, data classification, model risk management, and regulation (for example the EU AI Act, NIST AI RMF,
ISO/IEC 42001).

## 11. Everything else you will need

| Topic | Why it matters |
|---|---|
| **Context engineering and memory** | Short-term (conversation), long-term (facts, preferences), episodic memory; summarisation and retrieval strategies |
| **RAG and knowledge** | Chunking, hybrid search, reranking, GraphRAG, agentic RAG; the knowledge layer of most agents |
| **Structured output and tool schemas** | Reliable function calling; JSON schema; validation and retries |
| **Durable execution and queues** | Temporal, Step Functions, Inngest, or framework checkpointing for long-running, resumable work |
| **Observability** | OpenTelemetry traces across agents and tools; cost and latency dashboards; replay |
| **Guardrails** | Input/output filters, policy checks, PII redaction, topic limits (for example NeMo Guardrails, Guardrails AI, cloud-native guardrail services) |
| **Cost and performance** | Model routing (small model for easy steps), prompt caching, batching, parallel tool calls |
| **Agent skills / reusable capabilities** | Packaging instructions and scripts the agent loads on demand instead of stuffing the prompt |
| **Computer and browser use** | Agents operating GUIs; powerful and risky; strong sandboxing needed |
| **Sandboxed code execution** | Letting agents run code safely (containers, microVMs) |
| **Fine-tuning and model selection** | When to fine-tune, how to compare models on *your* eval set |
| **Multi-tenancy** | Per-tenant data isolation, quotas and policies (a stated focus of A2A 1.0) |
| **Platform engineering for agents** | Deployment, versioning, rollbacks, canaries, feature flags for prompts |
| **Org and process** | Ownership, on-call for agents, incident response, change management, ROI measurement |

## 12. Reference architecture for an enterprise agent platform

```mermaid
flowchart LR
    subgraph Clients
        W[Web / chat UI<br/>AG-UI]
        S[Slack / Teams]
        API[Other systems]
    end

    GW["API gateway<br/>authN/Z, rate limits, audit"]

    subgraph Runtime["Agent runtime"]
        ORCH[Orchestrator agent]
        A1[Specialist agent A]
        A2[Specialist agent B<br/>other team / framework]
        DUR[("Durable state<br/>checkpoints")]
        HITL[Approval service<br/>inbox, notifications]
    end

    subgraph Tools["Tool layer (MCP)"]
        M1[MCP server: CRM]
        M2[MCP server: Docs/RAG]
        M3[MCP server: Ticketing]
    end

    REG["Registry & policy<br/>agents + MCP servers, approvals"]
    IDP["Identity provider<br/>user + agent identities"]
    OBS["Observability & evals<br/>traces, datasets, scorers"]
    GR[Guardrails]

    W & S & API --> GW --> ORCH
    ORCH <-->|A2A| A2
    ORCH --> A1
    ORCH <--> DUR
    ORCH <--> HITL
    A1 --> M1 & M2
    A2 --> M3
    REG -.-> ORCH
    REG -.-> M1 & M2 & M3
    IDP -.-> GW
    IDP -.-> M1 & M2 & M3
    GR -.-> ORCH
    OBS -.-> ORCH
    OBS -.-> A2
    OBS -.-> M1
```

Principles behind it:

1. **Protocols at the boundaries** (MCP for tools, A2A for agents, AG-UI for users) so components are replaceable.
2. **The user's identity flows end to end**, so every system enforces its own permissions.
3. **State is durable**, so approvals and long tasks survive restarts.
4. **Everything observable**: one trace spans user request, agents and tools.
5. **Everything governed**: only registered, approved agents and tools are reachable.
6. **Evaluation is part of the pipeline**, not an afterthought.

## 13. Books

> **Check before buying.** Publication details below come from search results and my own knowledge. Book
> recommendations in this fast-moving area age quickly: check the edition date and the framework versions used, and
> prefer books published in 2025 or later for anything code-heavy. I did not read any of them for this guide.

**Foundations (age well)**

| Book | Why |
|---|---|
| *AI Engineering: Building Applications with Foundation Models*, Chip Huyen (O'Reilly, 2025) **[verified Dec 2026]** | Most consistently recommended; evaluation, RAG, agents, production. Not agent-specific, but the best "systems thinking" base. |
| *Designing Data-Intensive Applications* (2nd ed.), Martin Kleppmann and Chris Riccomini | Distributed-systems fundamentals that agent networks inherit (state, consistency, queues, retries). Background knowledge. |
| *Designing Machine Learning Systems*, Chip Huyen (O'Reilly) | MLOps, monitoring and iteration. Background knowledge. |

**Agent-focused**

| Book | Notes |
|---|---|
| *Building Applications with AI Agents*, Michael Albada (O'Reilly, 2025) **[verified Dec 2026]** | Solid introduction and design patterns; one comparison says its code is dated, so use it for concepts. |
| *AI Agents and Applications* (Manning, 2026) **[verified Dec 2026]** | Reported to cover LangGraph 1.0 and MCP. |
| *AI Agents in Action*, 2nd ed. (Manning, 2026) **[verified Dec 2026]** | Reported to cover the OpenAI Agents SDK and MCP. |
| *Build an AI Agent (From Scratch)* (Manning, 2026) **[verified Dec 2026]** | Builds an agent without a framework: excellent for understanding the loop. |
| *Building Agentic AI* (Pearson/Addison-Wesley) | Appeared in results; I did not verify author or contents. |
| *The LLM Engineering Handbook*, Paul Iusztin and Maxime Labonne (Packt) **[verified Dec 2026]** | End-to-end LLM application engineering. |
| *Building LLM-Powered Applications*, Valentina Alto (Packt, 2024) **[verified Dec 2026]** | Broader and older; includes agents. |

**Security and governance**

- OWASP Top 10 for Agentic Applications (free): read it end to end.
- NIST AI Risk Management Framework (free).

For protocols (MCP, A2A, AG-UI), **the official specs and docs are the primary text**: no book keeps up.

## 14. Courses and free resources

**[verified Dec 2026]** (existence checked; syllabi not always)

| Resource | Covers | Notes |
|---|---|---|
| DeepLearning.AI, *A2A: The Agent2Agent Protocol* (short course, about 1.5 hours, intermediate) | A2A with agents built in LangGraph, an MCP server, and an A2A client; exposing agents from ADK, LangGraph or BeeAI as A2A servers | Built with Google Cloud and IBM Research. Strongest match for LangGraph + MCP + A2A. No evaluation content. |
| DeepLearning.AI, *Evaluating and Improving Agentic Applications* | Evaluation | Listed on their agents page; I could not confirm the syllabus. Check the page. |
| DeepLearning.AI, *ACP: Agent Communication Protocol* | An earlier agent protocol | Exists; check how it relates to A2A before investing time. |
| Coursera, *Developing MCP-Powered Agentic AI Systems* and the *Hands-on Agentic AI* specialisation | MCP and agent building | Listed; syllabi not verified. |
| LangChain documentation on LangGraph interrupts and human-in-the-loop | HITL implementation | Primary source; labelled v1 alpha on some pages, so check the stable docs. |
| Strands Agents documentation and AWS blog posts on multi-agent patterns | Graph, swarm, agents-as-tools, A2A | strandsagents.com |
| modelcontextprotocol.io | The MCP spec, changelog, SDKs, tutorials | Always check the revision. |
| a2a-protocol.org | The A2A spec | Primary source. |
| docs.ag-ui.com, docs.copilotkit.ai | AG-UI and generative UI | Vendor-driven; verify event names against current docs. |

**From my own background knowledge** (not re-verified today; search for the current version before enrolling):

- **DeepLearning.AI short courses** on LangGraph ("AI Agents in LangGraph"), MCP ("Model Context Protocol: Build
  Rich-Context AI Apps with Anthropic"), multi-agent systems, and agentic RAG. Several are free.
- **LangChain Academy** (free courses on LangGraph and LangSmith evaluation).
- **Hugging Face Agents Course** (free, covers agent fundamentals across frameworks).
- **Anthropic and OpenAI engineering guides** on building effective agents, writing tools for agents and context
  engineering: short, practical and widely cited.
- **AWS Skill Builder / workshops** for Strands and Bedrock AgentCore; **Google Cloud Skills Boost** for ADK and A2A;
  **Microsoft Learn** for Azure AI Foundry and the Agent Framework.
- **Hands-on evaluation**: the documentation and tutorials for DeepEval, Langfuse, promptfoo and Inspect AI.

**Also useful:** the MCP blog, the A2A GitHub repository (samples), arXiv surveys on agent evaluation and agent
registries, and conference talks from AI Engineer, and cloud vendor events (watch for hands-on workshops).

### Accelerators and starter kits

Enterprise teams rarely start from a blank repository. An **accelerator** packages an opinionated starting point:
project structure, infrastructure as code, CI/CD, observability, auth, and sample agents. Evaluate any accelerator
against the topics in this guide (evaluation, identity, HITL, observability, governance) before adopting it.

- **NTT DATA Agentic App Accelerator.** NTT DATA has an accelerator of this name, which the author of this guide was
  told is publicly accessible. **I could not independently verify it**: searches for the exact name returned no product
  page, repository or documentation. What I found instead was NTT DATA's general agentic material (its *Smart AI Agent
  Ecosystem*, agentic application management and testing, and *Agentic AI Services for Hyperscaler AI Technologies*). To
  evaluate it, get the link from your NTT DATA contact or their GitHub organisation, then check what it includes (agent
  framework, deployment target, IaC, evaluation, security) and its licence and maintenance status.
- For how accelerators fit into a cloud deployment, see [agentic-platform-on-aws.md](agentic-platform-on-aws.md).
- **Do not confuse it with similarly named projects.** Microsoft publishes a differently owned repository,
  *agentic-applications-for-unified-data-foundation-solution-accelerator* (Microsoft Foundry agents, Microsoft Agent
  Framework, Fabric, deployed with the Azure Developer CLI). Nothing I found links it to NTT DATA.
- Hyperscalers also publish their own starter material (for example AWS samples for Strands and Bedrock AgentCore, and
  Azure and Google Cloud solution accelerators).

Questions to ask of any accelerator: Which framework and protocols (MCP, A2A, AG-UI)? Is evaluation built in? How is
identity handled end to end? Where do prompts and model versions live? What is the upgrade path when it changes?

## 15. Projects to build, in order

1. **Document Q&A with citations** (RAG): get retrieval quality and citations right.
2. **A tool-using agent**: 3 tools, bounded loop, structured logs.
3. **An MCP server** for a real internal-style API, with OAuth and a test client. Consume it from two different
   clients.
4. **A LangGraph workflow** with branching, retries and a human approval node using `interrupt()` and a persistent
   checkpointer. Kill the process while it is waiting, restart it and resume.
5. **An approval UI** (web or Slack) that shows the proposed action and arguments, with approve, edit and reject.
6. **An evaluation harness**: 30 cases, code and LLM-judge scorers, trajectory checks, a CI gate and a trace viewer.
7. **Two agents over A2A**, built with *different* frameworks, one delegating to the other; add Agent Cards.
8. **A mini registry**: a catalogue of Agent Cards and MCP servers with owner, status (draft/approved/deprecated) and a
   check that only approved ones are callable.
9. **A red-team pass**: plant prompt injections in documents and tool output; verify your guardrails and approvals
   contain the damage. Map findings to the OWASP agentic list.
10. **Observability and cost**: trace a request across two agents and three tools; build a cost-per-task dashboard.

## 16. Gaps beyond the technology

The sections above are mostly technical. Enterprise agent work also depends on these, which are easy to overlook:

| Area | What to learn |
|---|---|
| **Data foundations** | Data quality and lineage; **document-level access control** (the agent must never retrieve what the user could not open); keeping indexes in sync with source systems |
| **Product and business** | Choosing use cases with measurable value; success metrics and ROI; deciding which tasks should *not* be agentic |
| **Adoption and change management** | Training users, setting expectations about errors, defining who is accountable for an agent's actions |
| **Legal, privacy, compliance** | GDPR and data residency; retention of prompts and traces (they can contain personal data); vendor contracts; IP and copyright; EU AI Act risk class |
| **Model operations** | Model choice per task, routing and fallback, provider deprecations and silent model updates, quota planning, multi-provider portability |
| **FinOps** | Cost attribution per team and task, budgets and alerts, unit economics per completed task |
| **Incident response** | Kill switches, per-agent circuit breakers, prompt rollback, a playbook for "the agent did something wrong in production" |
| **Safe rollout** | Shadow mode (runs but does not act), then suggest-only, then supervised, then autonomous, each step justified by evaluation data |
| **Multi-agent debugging** | Cascading errors, context loss between agents, loops and ping-pong; needs trace tooling beyond ordinary logging |
| **Underlying engineering** | Distributed systems, platform engineering, security engineering, data engineering, and enough statistics to tell a real score change from noise |

## 17. A 12-month plan (January to December 2027)

**Assumptions.** About 6 hours a week (roughly 300 hours in the year): 2 hours reading and courses, 4 hours building.
If you have less time, stretch each month into two. If you have more, build more. **Build first, read second:** every
month ends with something that runs, in a repository you can show.

**Principles for staying ahead**

- **One running codebase all year.** Evolve a single "agent platform" project (you already have the start of one) rather
  than ten toy demos.
- **Evaluation from month 1.** It is the habit that separates serious practitioners from demo builders.
- **Learn the protocols from the specs**, not from blog posts. Specs are short and authoritative.
- **Write publicly** (notes, a repository README, short posts). Teaching forces understanding and builds a visible record.
- **Re-check this guide quarterly.** Protocols and frameworks change; the MCP spec is planned to revise in
  **March 2027 (target 2027-03-30)** and **September 2027 (target 2027-09-28)** **[verified Dec 2026]**, so schedule a
  read of each changelog.

### Quarter 1: Solid foundations (January to March)

Goal: a single, well-evaluated, secure agent you fully understand.

| Month | Learn | Build / deliverable | Done when |
|---|---|---|---|
| **Jan** | Agent loop from scratch; tool calling; structured output. Read *Build an AI Agent (From Scratch)* or write your own loop. Read Anthropic's *Building effective agents*. | A minimal agent loop with no framework and 3 tools, a step budget and structured logs | You can explain every line of the loop |
| **Feb** | **Evaluation.** Datasets, code scorers, LLM-as-judge, trajectory checks (DeepEval, Langfuse or agentevals). Start *AI Engineering* (Huyen), evaluation chapters. | **Eval harness v1** for this repo's RAG: 30 to 50 question/expected-page cases, retrieval and answer scores, run in CI | A prompt change that lowers the score fails the build |
| **Mar** | **MCP.** Read the spec and the 2026-07-28 changelog. Build a server with the official SDK; add OAuth. Check the new March spec revision if published. | An MCP server for a realistic internal-style API; your agent consumes it, and so does an IDE or chat client | Two different clients use your server |

*Checkpoint (end of March):* you have an agent loop, an eval harness and an MCP server. If evaluation is not in CI yet,
fix that before moving on.

### Quarter 2: Orchestration, HITL and data (April to June)

Goal: reliable multi-step workflows with humans in the right places, on well-governed data.

| Month | Learn | Build / deliverable | Done when |
|---|---|---|---|
| **Apr** | **LangGraph** (LangChain Academy, free): state, conditional edges, checkpointers, durable execution. Compare with Strands Graph and Swarm. | The same workflow implemented in **two** frameworks; note trade-offs | You can say which you would choose and why |
| **May** | **HITL.** `interrupt()` and resume, approval patterns, AG-UI or a custom approval UI (see the exercise in [open-ui-standards.md](open-ui-standards.md#13-build-exercise)), asynchronous approval via Slack or email. | A workflow with write actions that pauses for approve / edit / reject, **survives a process restart**, and resumes | Kill the process while waiting; it resumes correctly |
| **Jun** | **Data foundations for RAG.** Hybrid search, reranking, per-document permissions, incremental indexing, multi-document and multi-tenant design. | RAG v2: many documents, users and permission filters; retrieval evaluation set | A user can never retrieve a document they lack access to (tested) |

*Checkpoint (end of June):* a governed, human-supervised workflow on permissioned data, with evaluation. This is already
more than most demos.

### Quarter 3: Networks of agents and platform concerns (July to September)

Goal: agents that collaborate across boundaries, run in a real deployment, and are observable.

| Month | Learn | Build / deliverable | Done when |
|---|---|---|---|
| **Jul** | **A2A.** Take the DeepLearning.AI A2A course; read the spec; Agent Cards, tasks, streaming, auth. | Two agents built in **different frameworks** collaborating over A2A, each using MCP tools | Agent A delegates to agent B and gets a result |
| **Aug** | **Observability and cost.** OpenTelemetry for agents, trace viewers, cost per task, budgets, kill switch. | End-to-end traces across two agents and three tools; cost dashboard; per-agent budgets and a working kill switch | You can explain any past run from its trace |
| **Sep** | **Deployment.** Containers, CI/CD, secrets, a managed or self-hosted vector store, durable state in a database. Read the September MCP revision when published. | Deploy the platform to a cloud environment with infrastructure as code and a reproducible lock file | A fresh clone deploys with one command |

*Checkpoint (end of September):* a deployed multi-agent system with traces, budgets and CI evaluation.

### Quarter 4: Security, governance, scale and visibility (October to December)

Goal: hardened, governable, and demonstrably yours.

| Month | Learn | Build / deliverable | Done when |
|---|---|---|---|
| **Oct** | **Security.** Read the OWASP Top 10 for Agentic Applications end to end; prompt injection, tool poisoning, confused-deputy; identity propagation. | A **red-team suite** (poisoned documents, malicious tool output) and defences; findings mapped to OWASP categories | The suite runs in CI and injections are contained |
| **Nov** | **Registry and governance.** Agent Cards, MCP registry, approval workflows, policy as code, audit logs; skim the agent-registry survey (arXiv 2508.03095). | A mini registry: owner, status (draft, approved, deprecated), version; only approved agents and servers are callable | An unapproved agent cannot be invoked |
| **Dec** | **Consolidate.** Compliance basics (GDPR, EU AI Act risk classes, NIST AI RMF), incident playbook, cost review. Write up the year. | Public repository with architecture docs, a short write-up or talk, a retrospective, and the 2028 plan | Someone else can read it and reproduce your system |

### Weekly rhythm (about 6 hours)

| When | Time | Activity |
|---|---|---|
| Two weekday evenings | 1 hour each | Reading, a course lesson, or the spec |
| Weekend block | 3 to 4 hours | Build the month's deliverable |
| Friday, 15 minutes | | Update notes; record what broke and what you learned |
| First weekend of each month | +1 hour | Review last month's work; adjust this plan |

### Checkpoints and self-assessment

At the end of each quarter, ask:

1. Can I **demo it** end to end without hand-waving?
2. Do I have an **evaluation** that would catch a regression?
3. Can I **explain failures** from traces?
4. Could someone else **run it** from the README?
5. What is the **riskiest assumption** I have not tested yet?

### Optional accelerators

- **Community.** Join the MCP and A2A GitHub discussions, a local meetup, or a study group. Review open issues and
  contribute a small fix or sample.
- **Contribute to an open-source framework** (docs, examples, or a bug fix) to learn its internals.
- **Certifications are optional.** Cloud vendors offer agent and AI certifications; they help with employers but are
  secondary to a visible, working portfolio.
- **Teach.** Give an internal talk each quarter. Nothing exposes gaps faster.
- **Pair on a real problem.** A genuine workflow at your employer, with a sceptical domain expert, teaches more than any
  course.

### Risks to the plan

| Risk | Mitigation |
|---|---|
| Tools and protocols change under you | Pin versions; read changelogs at the quarterly checkpoints; keep tools behind MCP and agents behind A2A so frameworks stay replaceable |
| Tutorial hopping instead of building | Rule: no new course until the current deliverable runs |
| Scope creep into multi-agent too early | Do not start Q3 until Q1 and Q2 checkpoints are met |
| Skipping evaluation "just this once" | Make the CI gate non-negotiable from February |
| Falling behind | Drop optional reading, never the monthly deliverable; stretch the plan rather than skipping stages |

## 18. Glossary

| Term | Meaning |
|---|---|
| **Agent** | An LLM that decides actions in a loop, using tools |
| **Agentic RAG** | RAG where the agent chooses when and how to retrieve |
| **MCP** | Model Context Protocol: standard for connecting agents to tools, data and prompts |
| **A2A** | Agent2Agent protocol: standard for agents discovering and delegating to other agents |
| **Agent Card** | JSON description of an A2A agent (identity, skills, endpoint, auth) |
| **AG-UI** | Event protocol streaming agent activity to a user interface |
| **Generative UI** | UI components created or selected by the agent at run time |
| **HITL** | Human-in-the-loop: a person approves, edits or provides input at defined points |
| **Interrupt** | A pause in an agent run that waits for external input |
| **Checkpoint** | Persisted agent state allowing pause and resume |
| **Durable execution** | Running work that survives crashes and restarts, and can wait for days |
| **Trajectory** | The full sequence of an agent's steps and tool calls |
| **LLM-as-judge** | Using a model with a rubric to score outputs |
| **Prompt injection** | Malicious instructions hidden in content the agent reads |
| **Excessive agency** | An agent having more permissions or autonomy than its task needs |
| **Registry** | A catalogue of agents or tools with metadata, ownership and approval status |
| **Context engineering** | Deciding what information the model sees, when and how |
| **Swarm / Graph / Agents-as-tools** | Multi-agent patterns: dynamic handoffs / fixed DAG / specialists called like functions |

## Sources

Checked while writing this guide (December 2026):

- MCP: [2026-07-28 release](https://blog.modelcontextprotocol.io/posts/2026-07-28/),
  [spec changelog](https://modelcontextprotocol.io/specification/2026-07-28/changelog.md),
  [Agentic AI Foundation on MCP 2026](https://aaif.io/blog/mcp-2026-changes-the-rules),
  [The Register coverage](https://www.theregister.com/a/5280027)
- A2A: [Linux Foundation, A2A one year on (April 2026)](https://www.linuxfoundation.org/press/a2a-protocol-surpasses-150-organizations-lands-in-major-cloud-platforms-and-sees-enterprise-production-use-in-first-year),
  [Google Open Source Blog anniversary](https://opensource.googleblog.com/2026/04/a-year-of-open-collaboration-celebrating-the-anniversary-of-a2a.html),
  [Linux Foundation launch (June 2025)](https://linuxfoundation.org/press/linux-foundation-launches-the-agent2agent-protocol-project-to-enable-secure-intelligent-communication-between-ai-agents)
- Registries: [Google Cloud Agent Registry and A2A](https://docs.cloud.google.com/agent-registry/a2a-protocol),
  [Survey of AI Agent Registry Solutions (arXiv 2508.03095)](https://arxiv.org/abs/2508.03095)
- HITL: [LangGraph interrupts](https://docs.langchain.com/oss/python/langgraph/interrupts),
  [LangChain human-in-the-loop](https://docs.langchain.com/oss/python/langchain/human-in-the-loop.md),
  [AG-UI](https://github.com/ag-ui-protocol/ag-ui) and [docs](https://docs.ag-ui.com/introduction.md),
  [AWS on AG-UI with Bedrock AgentCore](https://aws.amazon.com/blogs/machine-learning/build-generative-ui-for-ai-agents-on-amazon-bedrock-agentcore-with-the-ag-ui-protocol/)
- Frameworks: [Strands Agents 1.0](https://strandsagents.com/blog/strands-agents-1-0/),
  [AWS Open Source Blog on Strands 1.0](https://aws.amazon.com/blogs/opensource/introducing-strands-agents-1-0-production-ready-multi-agent-orchestration-made-simple),
  [Strands multi-agent API reference](https://strandsagents.com/latest/documentation/docs/api-reference/multiagent/)
- Evaluation: [LangChain, trajectories vs outputs](https://www.langchain.com/resources/llm-evaluation-framework),
  [MLflow agent evaluation comparison](https://mlflow.org/top-5-agent-evaluation-frameworks/),
  [Langfuse on agent evaluation](https://langfuse.com/resources/engineering/ai-agent-evaluation),
  [LangChain agentevals](https://github.com/langchain-ai/agentevals),
  [ACL 2026 survey of agent evaluation](https://aclanthology.org/2026.findings-acl.1330.pdf)
- Security: [OWASP Top 10 for Agentic Applications 2026](https://genai.owasp.org/resource/owasp-top-10-for-agentic-applications-for-2026/)
- Books: [KDnuggets, 5 best books for agentic AI 2026](https://www.kdnuggets.com/5-best-books-for-building-agentic-ai-systems-in-2026),
  [Top books on AI agents](https://newsletter.victordibia.com/p/top-books-on-ai-agents-in-2025),
  [DEV Community reading list](https://dev.to/somadevtoo/the-ai-engineers-reading-list-for-2026-10-books-that-matter-51fp)
- Courses: [DeepLearning.AI, A2A course](https://www.deeplearning.ai/short-courses/a2a-the-agent2agent-protocol),
  [DeepLearning.AI agents courses](https://www.deeplearning.ai/courses?topics=Agents),
  [Coursera, Developing MCP-Powered Agentic AI Systems](https://www.coursera.org/learn/developing-mcp-powered-agentic-ai-systems/reviews)

Search results for books and courses came partly from blogs and affiliate-driven lists, which vary in quality.
