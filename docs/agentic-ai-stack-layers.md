# The agentic AI stack: application, agent, inference and model layers

A layer-by-layer explanation of what makes up an agentic system, with the **generic concepts first** and then
**what AWS, Azure (Microsoft Foundry) and Google Cloud offer at each layer**.

> **Reliability tags.** **[verified Dec 2026]** = checked against official documentation or announcements while writing.
> **[single source]** = one source only. **[background]** = my own knowledge, not re-checked today.
> **[not verified]** = I looked and could not confirm it. Prices, quotas, model names and product names change
> frequently: treat this as a map, then read the current vendor documentation before deciding.

## Contents

1. [The stack at a glance](#1-the-stack-at-a-glance)
2. [Application layer](#2-application-layer)
3. [Agent layer](#3-agent-layer)
4. [Inference layer](#4-inference-layer)
5. [Model layer](#5-model-layer)
6. [Foundations beneath the layers: infrastructure and data](#6-foundations-beneath-the-layers)
7. [Cross-cutting concerns](#7-cross-cutting-concerns)
8. [One request through all the layers](#8-one-request-through-all-the-layers)
9. [Platform offerings by layer: summary](#9-platform-offerings-by-layer-summary)
10. [Decisions per layer](#10-decisions-per-layer)
11. [Failure modes by layer](#11-failure-modes-by-layer)
12. [Mapping to this repository](#12-mapping-to-this-repository)
13. [Sources](#sources)

---

## 1. The stack at a glance

```mermaid
flowchart TB
    subgraph APP["APPLICATION layer: what users touch"]
        A1["Products, UIs, copilots, workflows<br/>user identity, business rules"]
    end
    subgraph AG["AGENT layer: reasoning and action"]
        A2["Orchestration, tools (MCP), memory,<br/>agent-to-agent (A2A), guardrails, human approval"]
    end
    subgraph INF["INFERENCE layer: running models"]
        A3["Model APIs and serving: routing, quotas,<br/>caching, batching, capacity, gateways"]
    end
    subgraph MOD["MODEL layer: the models themselves"]
        A4["Foundation, open-weight, fine-tuned,<br/>embedding, reranking, multimodal models"]
    end
    subgraph FND["Foundations"]
        F1["Infrastructure: GPUs/accelerators, network, compute"]
        F2["Data: stores, vector databases, pipelines, permissions"]
    end
    XC["Cross-cutting: security & identity, evaluation, observability, governance, cost"]

    APP --> AG --> INF --> MOD --> FND
    AG --> F2
    XC -.-> APP & AG & INF & MOD
```

| Layer | Question it answers | Typical owner | What "good" looks like |
|---|---|---|---|
| **Application** | What problem does the user solve, and how do they interact? | Product and application teams | Clear value, safe UX, user identity respected |
| **Agent** | How does the system decide and act on the user's behalf? | AI/agent engineering | Reliable, bounded, auditable behaviour |
| **Inference** | How are model calls served, at what latency, throughput and cost? | Platform / MLOps / cloud | Predictable latency and spend, graceful degradation |
| **Model** | Which model, trained or tuned how, for which task? | AI/ML engineering | Right capability for the cost, measured on your own evaluation set |

Keeping the layers separate is what lets you **swap a model without rewriting the agent**, **change cloud without
rewriting the application**, and **reason about cost and failure** (see sections 10 and 11).

## 2. Application layer

### Generic

The part users actually see: a chat window, a copilot embedded in a tool, a back-office workflow, an API consumed by
other systems. It owns:

- **User experience**: streaming, approvals, rich generated UI (see [open-ui-standards.md](open-ui-standards.md))
- **User identity and permissions**: the user's identity must flow down through agents and tools
- **Business rules and state**: sessions, workflows, data the product owns
- **Non-AI behaviour**: everything deterministic that should stay deterministic
- **Product measurement**: adoption, task success, satisfaction, ROI

Principle: the application layer should **not contain prompts or model calls scattered through UI code**. Call the agent
layer through a clean interface (in this repository, `ui/` calls services and never talks to the model directly).

### Platform offerings

| Concern | AWS | Azure | Google Cloud |
|---|---|---|---|
| Hosting the app | ECS/EKS/Lambda, App Runner, Amplify [background] | App Service, Container Apps, AKS [background] | Cloud Run, GKE [background] |
| End-user auth | Cognito, or any IdP (Okta, Entra ID) via AgentCore Identity **[verified]** | Entra ID / External ID [background] | Identity Platform / Cloud IAM [background] |
| UI protocols | AG-UI endpoint on AgentCore Runtime **[verified]** | AG-UI integration in Microsoft Agent Framework **[verified]** | A2UI and A2A (Google projects) **[verified]** |
| Ready-made assistants | Amazon Q family [background] | Microsoft Copilot Studio **[verified exists]** | Gemini Enterprise [background] |

## 3. Agent layer

### Generic

The agent layer turns a model into something that **acts**:

| Component | Role |
|---|---|
| **Orchestration** | The loop (model, tool call, result, ...), or a workflow/graph, swarm or hierarchy |
| **Tools** | Functions, APIs and data sources, ideally behind **MCP** |
| **Memory and context** | Conversation state, long-term memory, retrieval (RAG), context-window management |
| **Agent-to-agent** | Delegation to other agents over **A2A** |
| **Guardrails and policy** | Input/output filters, permission checks on every tool call |
| **Human-in-the-loop** | Pause, approve, edit, resume (needs durable state) |
| **Limits** | Step, token and spend budgets; timeouts; loop detection |
| **Identity** | Agent identity plus delegated user permissions |

It is where **non-determinism and risk concentrate**, so evaluation and observability matter most here
(see [agentic-ai-learning-guide.md](agentic-ai-learning-guide.md)).

### Platform offerings

| | AWS | Azure | Google Cloud |
|---|---|---|---|
| **Open-source framework** | Strands Agents **[verified]** | Microsoft Agent Framework (1.0, .NET and Python) **[verified]** | Agent Development Kit (Python, Java, TypeScript, Go, Kotlin) **[verified]** |
| **Managed runtime** | Amazon Bedrock AgentCore Runtime; **Harness** (managed loop) **[verified]** | Foundry Agent Service, hosted agents **[verified; check GA status]** | Gemini Enterprise Agent Platform, Agent Runtime (formerly Agent Engine) **[verified]** |
| **Tool gateway** | AgentCore Gateway (+ Policy) **[verified]** | Tool integrations in Foundry [background] | [background] |
| **Memory** | AgentCore Memory **[verified]** | Foundry agent memory/threads [background] | Sessions and memory services (referenced for ADK) **[verified]** |
| **Agent identity** | AgentCore Identity **[verified]** | Entra Agent ID **[verified]** | Cloud IAM / workload identity [background] |
| **Registry** | AgentCore Registry **[verified]** | Entra directory / Foundry catalogue [background] | Agent Registry (A2A Agent Cards) **[verified]** |

Details are in [agentic-platform-on-aws.md](agentic-platform-on-aws.md), section 2 onwards.

## 4. Inference layer

This is the least visible layer and the one that controls **latency, throughput, availability and most of your bill**.

### 4.1 What inference is

**Inference** is running a trained model to produce output. For an LLM it has two phases:

1. **Prefill**: the model reads the whole prompt (input tokens) in parallel. Cost and time grow with prompt length.
2. **Decode**: the model generates output tokens **one at a time**, each depending on the previous ones. Time grows
   with output length, and this phase is typically the slow part.

Key terms:

| Term | Meaning |
|---|---|
| **Token** | The unit of text a model reads and writes (a word piece). Different models tokenise differently, so "tokens per second" is not comparable across models without care **[verified]** |
| **TTFT** | Time to first token (perceived responsiveness; dominated by prefill and queueing) |
| **Tokens per second** | Decode speed per request |
| **Throughput** | Total tokens per second across all requests on a deployment |
| **Context window** | Maximum input plus output tokens per request |
| **Rate limit / quota** | Caps on requests or tokens per minute, per model and region |
| **Provisioned capacity** | Reserved throughput you pay for whether or not you use it |

Agents make this layer matter more than chatbots: **one user task can trigger 5 to 50 model calls**, each carrying a
growing context (tool results, history), so token volume, latency and rate limits multiply.

### 4.2 Ways to get inference

| Mode | How it works | Pros | Cons | Best for |
|---|---|---|---|---|
| **Serverless / pay-per-token API** | Shared multi-tenant capacity, billed per input/output token | No ops, instant start, elastic | Shared limits, variable latency, throttling at peaks | Most workloads, prototypes, spiky traffic |
| **Provisioned / reserved throughput** | You reserve capacity (units) for a model, fixed price | Predictable latency and availability, priority over pay-as-you-go | You pay when idle; commitments; sizing needed | Steady, latency-sensitive production traffic |
| **Batch / deferred** | Submit jobs, results within hours, discounted | About half price in several offerings | No real-time response | Bulk classification, extraction, evaluation runs, indexing |
| **Priority / flex tiers** | Pay more for faster service, or less for slower | Tune cost against latency per call | Provider-specific | Mixed interactive and background traffic |
| **Dedicated or self-hosted endpoints** | You run the model on your own GPUs (managed endpoint or Kubernetes) | Control, data locality, custom and open-weight models, possibly lower cost at high steady volume | You own scaling, GPU supply, patching, optimisation | Open-weight models, strict data control, very high volume |

Choosing is mostly a question of **traffic shape** (steady vs spiky), **latency need**, **data/residency rules**, **which
models you need** and **team capability** (see section 10).

### 4.3 Optimisation techniques (what makes serving fast and cheap)

These matter when you **self-host**, and explain what managed services do for you and what their options mean.

| Technique | What it does | Effect |
|---|---|---|
| **KV cache** | Stores attention keys/values so earlier tokens are not recomputed during decoding | Essential for speed; **grows with context length and batch size and quickly dominates GPU memory** **[verified]** |
| **Prefix / prompt caching** | Reuses computation for a repeated prompt prefix across requests | Lower latency and cost for agents, whose system prompts and tool definitions repeat on every call **[verified]** |
| **Continuous (in-flight) batching** | Adds and removes requests from a running batch instead of waiting for the slowest | Much higher GPU utilisation **[verified]** |
| **PagedAttention** | Manages KV memory in pages to avoid fragmentation (used by vLLM) | More concurrent requests per GPU **[verified]** |
| **Speculative decoding** | A small draft model proposes tokens that the large model verifies in fewer steps | Lower latency, especially at small batch sizes **[verified]** |
| **Quantisation** | Lower-precision weights and/or KV cache (for example FP8, INT8, AWQ, GPTQ) | Less memory, higher speed, small quality loss; gains depend on hardware **[verified]** |
| **Model routing / cascades** | Send easy requests to a small model and hard ones to a large model | Large cost savings if routing quality is good |
| **Parallelism** | Split a model across GPUs (tensor/pipeline), or replicate it | Fit big models; scale throughput |

**Design implication for agents:** keep the **stable part of the prompt first** (system prompt, tool definitions) and
variable content last, so prompt caching can reuse the prefix. Bedrock, for instance, caches designated prefixes for a
short window **[verified]**.

### 4.4 The inference "control plane": gateways, routing, fallback

Most enterprises put a **model gateway** in front of providers, so applications and agents call one stable API:

- **Routing** to a model per task, tenant or cost class
- **Fallback** to another model, region or provider on errors and throttling
- **Rate limiting and budgets** per team, application or user (tokens, not just requests)
- **Caching** of identical or semantically similar requests (use semantic caching cautiously)
- **Guardrails**, PII redaction, logging and audit
- **Observability** (latency, tokens, cost, errors per model)

Examples: LiteLLM proxy, Kong AI Gateway, Envoy AI Gateway, Portkey, and cloud-native equivalents **[background]**;
cloud API gateways with token-based limits; cross-region inference profiles from the cloud itself.

### 4.5 Platform offerings

#### AWS

- **Amazon Bedrock** (serverless model API over many providers). Inference features **[verified Dec 2026]**:
  - **Service tiers** on the same API: **Standard, Flex, Priority and Reserved**, chosen per call (Flex for
    cost-sensitive latency-tolerant work, Priority at a premium; Reserved requires a commitment).
  - **Batch inference** at about **50% lower price** than on-demand for select models.
  - **Cross-region inference**: routes requests to less busy regions for bursts and failover, at on-demand pricing.
  - **Prompt caching**: designated prompt prefixes cached for about five minutes in an account-specific cache.
  - **Provisioned Throughput**: reserved model units (pricing via the account team for many models).
  - **Intelligent prompt routing** exists, but I could not confirm how it works or is priced **[not verified]**.
- **Amazon SageMaker AI** (bring and host your own models). Four inference options **[verified]**: **real-time**,
  **batch transform**, **asynchronous** (queued, large payloads, seconds-to-minutes tolerance) and **serverless**
  (scales to zero; some real-time features such as GPUs and VPC configuration are unavailable, and provisioned
  concurrency can avoid cold starts). I could not confirm current details of inference components **[not verified]**.
- **Self-hosting on EKS/ECS** with vLLM, TensorRT-LLM and similar, on GPU instances or AWS accelerators [background].
- **Limits and capacity**: see the Bedrock "Capacity, limits and cost optimisation" documentation **[verified exists]**.

#### Azure (Microsoft Foundry)

**Deployment types** control *where data is processed* and *how you pay* **[verified Dec 2026]**:

| Type | Meaning |
|---|---|
| **Global Standard** | Pay per token, processed in any region; the usual starting point |
| **Data Zone Standard** | Pay per token, processing kept inside a data zone (for example EU or US) |
| **Regional / Standard** | Pay per token, single region |
| **Global / Data Zone / Regional Provisioned** | Reserved capacity in **PTUs** (provisioned throughput units); each draws from its **own quota pool**; extra quota via a request form |
| **Global Batch** | Asynchronous, about a **24-hour** completion target, about **50% cheaper** than Global Standard, separate quota |

- **Model router**: Foundry offers a router that picks a model per request; I could not confirm its deployment type
  and quota rules **[not verified]**.
- **Not every model supports every deployment type**: check the model's availability table **[verified]**.
- Azure OpenAI deployments and Foundry model deployments are the same family. This repository already calls an Azure
  OpenAI endpoint (`/openai/v1`) **[from this project]**.

#### Google Cloud (Gemini Enterprise Agent Platform, formerly Vertex AI)

- **Provisioned Throughput**: a fixed-cost subscription reserving throughput for a model in a chosen location,
  measured in **generative AI scale units**; requests above the purchased amount return **429**; provisioned requests
  are **prioritised over pay-as-you-go** traffic **[verified]**.
- **Deferred tier** for asynchronous calls is generally available **[verified from release notes]**; batch prediction
  and tuning have their own quotas **[verified]**.
- **Partner models** (for example Claude and Mistral) are offered as **serverless managed APIs** (nothing to
  provision) **[verified]**.
- Context caching **[not verified: nothing relevant in my results]**.

#### Self-hosting engines (any cloud, or on-premises)

| Engine / system | Notes **[background unless tagged]** |
|---|---|
| **vLLM** | The ecosystem default; PagedAttention; broad model support; generally described as most mature **[single source]** |
| **SGLang** | Strong for multi-call and structured workloads; some benchmarks show a throughput lead over vLLM, but figures conflict **[single source]** |
| **TensorRT-LLM** | NVIDIA-only; highest performance for experts, with heavier compilation **[single source]** |
| **TGI** | Multi-backend serving **[single source]** |
| **llm-d, NVIDIA Dynamo, AIBrix** | Kubernetes-native distributed serving layers built on engines like vLLM: scheduling, autoscaling, LoRA management **[single source]** |
| **NVIDIA NIM, Triton, KServe** | Common in enterprise stacks; **[not verified: my searches returned nothing on them]** |
| **llama.cpp, Ollama** | Local and edge use, development laptops [background] |

Benchmark numbers in blog posts conflict and depend on hardware, model and workload: **benchmark your own traffic**.

## 5. Model layer

### Generic

The model layer is the set of trained models your system can call. It is a **portfolio**, not a single choice.

| Model type | Used for | Notes |
|---|---|---|
| **Frontier / proprietary LLMs** | Hard reasoning, complex tool use, coding | Highest capability and cost; accessed via APIs |
| **Open-weight LLMs** | Self-hosting, tuning, data control, cost at scale | You manage serving; check licences |
| **Small / specialised models** | High-volume simple tasks, routing, classification, on-device | Cheap and fast; limited reasoning |
| **Reasoning models** | Multi-step problems | More tokens per answer, higher latency and cost |
| **Embedding models** | Turning text into vectors for search and RAG | Must match between indexing and querying |
| **Rerankers** | Reordering retrieved passages for relevance | Improves RAG precision |
| **Multimodal models** | Images, audio, documents | Different pricing and limits |
| **Guard / classifier models** | Safety and policy checks | Cheap, run on every request |

### Choosing and adapting models

1. **Define the task and measure it.** Build an evaluation set from real cases (see the learning guide); compare models
   on **your** data, not on public leaderboards.
2. **Start with the strongest model, then optimise down**: replace with smaller models step by step where evaluation
   shows no loss. Route by difficulty.
3. **Match model to agent role**: a capable model for planning, a cheap one for extraction and summarising steps.
4. **Adapt only when needed**, in this order: better prompts and tool descriptions, then retrieval, then
   fine-tuning.
5. **Fine-tuning options**: supervised fine-tuning, parameter-efficient methods (LoRA), preference tuning,
   **distillation** (a small model trained on a large model's outputs). Worth it for consistent style or format, narrow
   high-volume tasks and cost reduction; **not** a good way to inject changing facts (use retrieval).
6. **Plan for model lifecycle.** Models are deprecated on a schedule. Google's release notes, for example, record
   discontinued Gemini 2.0 Flash models (including their Provisioned Throughput) and a scheduled shutdown of Grok 4.1
   models on 20 August 2026 **[verified]**. Pin versions, re-run evaluations on every upgrade, and keep a fallback
   model.
7. **Check licences and data terms**: commercial use, data retention and training-on-your-data terms, geographic
   availability.

### Platform offerings

| | AWS | Azure (Foundry) | Google Cloud |
|---|---|---|---|
| **Model catalogue** | Amazon Bedrock: models from many providers behind one API **[verified: described in AWS docs as models inside or outside Bedrock work with AgentCore]** | Foundry model catalogue, including Azure OpenAI models **[verified exists]** | **Model Garden**: 200+ first-party, third-party and open-source models **[verified]** |
| **First-party models** | Amazon Nova family [background] | OpenAI models via Azure OpenAI; Microsoft models [background] | Gemini family **[verified]** |
| **Third-party via the cloud** | Several providers on Bedrock [background] | Several providers [background] | Partner models such as Claude and Mistral as serverless APIs **[verified]** |
| **Fine-tuning / customisation** | Bedrock customisation and SageMaker training [background]; **Custom Model Import [not verified]** | Foundry fine-tuning [background] | Supervised fine-tuning; **Provisioned Throughput supports inference of supervised fine-tuned Gemini models** **[verified]** |
| **Bring your own / open-weight** | SageMaker AI, EKS | Foundry managed compute, AKS [background] | Model Garden open models, GKE [background] |
| **Embeddings** | Bedrock embedding models [background] | Azure OpenAI embeddings: this repository uses `text-embedding-3-small` **[from this project]** | Gemini embedding models [background] |
| **Evaluation of models** | Bedrock evaluation, AgentCore Evaluations (agent level) **[verified for AgentCore]** | Foundry evaluation tooling [background] | Model evaluation service with its own quota **[verified exists]** |

## 6. Foundations beneath the layers

### Infrastructure

- **Compute and accelerators**: GPUs (NVIDIA) and cloud accelerators for self-hosting; CPUs for agents, tools and
  gateways. Agents themselves are **I/O-bound**, not compute-bound.
- **Network and isolation**: VPC/VNet endpoints, private connectivity to model APIs, egress controls, sandboxes (microVMs)
  for agent-run code.
- **Platform**: containers, Kubernetes, serverless, durable workflow engines.
- **Capacity**: GPU availability and quotas are real constraints for self-hosting and for provisioned capacity.

### Data

- **Stores**: relational, document, object storage; **vector databases** (Weaviate, pgvector, OpenSearch, Pinecone)
  for retrieval.
- **Pipelines**: ingestion, chunking, embedding, refresh, deletion.
- **Permissions**: document-level access control so retrieval never exceeds the user's rights.
- **Quality and lineage**: stale or duplicated data silently degrades every layer above it.

## 7. Cross-cutting concerns

| Concern | How it shows up at each layer |
|---|---|
| **Security** | Application: authN/Z, input handling. Agent: prompt injection, tool abuse, least privilege. Inference: key and network protection, data-in-transit, no training on your data. Model: supply chain, licences. |
| **Identity** | User identity (application), agent identity and delegation (agent), service identity to model endpoints (inference). |
| **Evaluation** | Product metrics (application), task and trajectory quality (agent), latency/throughput/cost benchmarks (inference), capability on your data (model). |
| **Observability** | Traces and user journeys (application), trajectories and tool calls (agent), tokens/latency/errors per model (inference), quality drift (model). |
| **Governance and compliance** | Risk classification and approvals, data residency (inference deployment type), model approval lists, audit trails. |
| **Cost** | See section 8: the bill is driven by the inference and model layers, but caused by decisions in the agent layer. |

## 8. One request through all the layers

```mermaid
sequenceDiagram
    actor U as User
    participant APP as Application
    participant AG as Agent layer
    participant GW as Inference gateway / API
    participant MD as Model (serving)
    participant T as Tools / data

    U->>APP: "Why did revenue drop in Q3?"
    APP->>AG: request + user identity
    AG->>GW: call 1: plan (system prompt + tools + question)
    GW->>MD: route to a capable model
    MD-->>GW: tool call: query_sales(...)
    GW-->>AG: response (tokens in/out recorded)
    AG->>T: query_sales (with the user's permissions)
    T-->>AG: rows
    AG->>GW: call 2: (prompt + results)
    GW->>MD: same model; prompt prefix cached
    MD-->>GW: analysis text
    GW-->>AG: response
    AG-->>APP: answer + sources
    APP-->>U: streamed answer
```

What to notice:

- **Two or more model calls** for one question; each repeats the system prompt and tool definitions, so **prompt caching
  pays off** in the inference layer.
- **The agent layer decides how many calls happen**; the **inference layer decides how fast and how much each costs**; the
  **model layer decides how good the result is**.
- **Rough cost model** (use your provider's current prices):

  `cost per task = Σ over calls ( input tokens × input price + output tokens × output price − cached-token savings )`
  `+ tool and infrastructure costs`

  Then multiply by tasks per day, and compare against provisioned or self-hosted capacity. Output tokens usually cost
  more than input tokens, and reasoning models produce many more of them.
- **Latency budget**: `queueing + prefill + decode per call` × number of calls, plus tool time and human waits. A
  fourteen-call agent with two-second calls is already half a minute: stream progress, run independent steps in
  parallel and use faster tiers where the user is waiting.

## 9. Platform offerings by layer: summary

| Layer | AWS | Azure (Foundry) | Google Cloud |
|---|---|---|---|
| **Application** | Amplify/ECS/EKS/Lambda, Cognito; AG-UI endpoint on AgentCore | App Service/Container Apps/AKS, Entra ID; AG-UI in Agent Framework; Copilot Studio | Cloud Run/GKE, Identity Platform; A2UI; Gemini Enterprise |
| **Agent** | Strands, AgentCore (Runtime, Harness, Memory, Gateway, Identity, Policy, Registry, Evaluations, Observability) | Microsoft Agent Framework, Foundry Agent Service, Entra Agent ID | ADK, Gemini Enterprise Agent Platform (Agent Runtime, Agent Registry) |
| **Inference** | Bedrock (tiers, batch, cross-region, prompt caching, provisioned throughput), SageMaker AI (real-time, batch, async, serverless), EKS self-hosting | Deployment types (Global/Data Zone/Regional × Standard/Provisioned/Batch), PTUs, model router | Provisioned Throughput (scale units), Deferred tier, batch prediction, partner serverless APIs |
| **Model** | Bedrock catalogue, Nova, customisation, SageMaker | Foundry catalogue, Azure OpenAI, fine-tuning | Model Garden (200+), Gemini, partner models, tuning |
| **Foundations** | EC2/GPU, VPC, S3, OpenSearch, pgvector on RDS | VMs/GPU, VNet, Blob, AI Search, Cosmos DB | GCE/GPU/TPU, VPC, Cloud Storage, Vertex search, AlloyDB |

(Foundations row is background knowledge.)

## 10. Decisions per layer

### Application

- Which interaction pattern: chat, embedded copilot, workflow, API?
- Where is human approval required?
- How does user identity flow downward?

### Agent

- Workflow or agent? One agent or several? (Start simple.)
- Which framework, behind which protocol boundaries (MCP, A2A, AG-UI)?
- Which managed runtime vs self-hosted?

### Inference

| Question | If yes | If no |
|---|---|---|
| Is traffic steady and latency-sensitive? | Provisioned/reserved capacity | Pay-per-token serverless |
| Is work non-interactive (bulk, evaluation, indexing)? | Batch / deferred / flex tiers (about half price in several offerings) | Standard / priority |
| Do rules require data to stay in a region or zone? | Regional or data-zone deployment types | Global deployment (usually cheapest and highest quota) |
| Do you need open-weight or custom models? | Self-host (SageMaker, EKS/AKS/GKE with vLLM etc.) or the cloud's managed hosting of open models | Managed APIs |
| Is volume very high and stable? | Evaluate self-hosting cost vs provisioned APIs | Managed APIs |
| Are you hitting rate limits? | Add a gateway with fallback and queueing; request quota; spread across regions | Monitor usage |

### Model

- Which models for which roles (planner, worker, embedder, reranker, guard)?
- Is evaluation on your data in place before any switch?
- Is there a pinned version and a fallback model?

## 11. Failure modes by layer

| Layer | Typical failures | Mitigations |
|---|---|---|
| **Application** | Misleading approval screens, leaked data in UI, confused identity | Render approvals from actual tool arguments; enforce user permissions end to end |
| **Agent** | Loops, wrong tool, prompt injection, runaway cost, lost context between agents | Step and spend budgets, least privilege, guardrails, trajectory evaluation, traces |
| **Inference** | 429 throttling, latency spikes, regional outages, quota exhaustion, cold starts | Gateway with fallback, cross-region profiles, provisioned capacity for critical paths, queues, alerts on error and throttle rates |
| **Model** | Hallucination, silent quality change after a provider update, deprecation, licence issues | Pinned versions, regression evaluation, fallback models, licence review |
| **Foundations** | Stale or unauthorised data, GPU shortage, network exfiltration | Permission-aware indexes, capacity planning, egress controls |

Tag every metric and trace with the layer it belongs to, so incidents are routed to the right team quickly.

## 12. Mapping to this repository

| Layer | In this project |
|---|---|
| **Application** | `app.py` and `ui/` (Streamlit pages: Chat and Agentic RAG) |
| **Agent** | `rag/agent.py` (Strands agent with `search_document` and `search_web`), `rag/classic.py`, `chat/service.py` |
| **Inference** | Azure OpenAI deployments reached through `clients.get_openai_client()` and the `/openai/v1` base URL; no gateway, caching or fallback yet |
| **Model** | Chat deployment (`AZURE_COMPLETION_MODEL`) and embedding deployment (`text-embedding-3-small`) |
| **Foundations** | Embedded Weaviate (`.weaviate_data/`) and `pypdf` ingestion |

Gaps the layers reveal: **no inference gateway** (no fallback, budgets or caching), **no pinned model versions or
regression evaluation** for model changes, and **no token or cost telemetry**. Those would be the first additions
for production (see [operations.md](operations.md)).

## Sources

Checked while writing (December 2026):

- Bedrock inference: [Bedrock pricing and service tiers](https://aws.amazon.com/bedrock/pricing/),
  [service tiers](https://aws.amazon.com/es/bedrock/service-tiers/),
  [Capacity, limits and cost optimisation](https://docs.aws.amazon.com/id_id/bedrock/latest/userguide/capacity-limits-cost-optimization.html)
- SageMaker AI: [Inference options](https://docs.aws.amazon.com/sagemaker/latest/dg/deploy-model-options.html),
  [Asynchronous inference](https://docs.aws.amazon.com/sagemaker/latest/dg/async-inference.html),
  [Serverless inference](https://docs.aws.amazon.com/sagemaker/latest/dg/serverless-endpoints.html)
- Foundry: [Deployment types](https://learn.microsoft.com/azure/foundry/foundry-models/concepts/deployment-types),
  [Provisioned throughput](https://learn.microsoft.com/azure/foundry/openai/concepts/provisioned-throughput),
  [Deployments overview](https://learn.microsoft.com/en-us/azure/foundry/concepts/deployments-overview)
- Google: [Provisioned Throughput](https://docs.cloud.google.com/vertex-ai/generative-ai/docs/resources/provisioned-throughput),
  [Gemini Enterprise Agent Platform release notes](https://docs.cloud.google.com/gemini-enterprise-agent-platform/release-notes),
  [Using partner models](https://docs.cloud.google.com/vertex-ai/generative-ai/docs/partner-models/use-partner-models)
- Serving engines: [LLM inference engines compared 2026](https://dev.to/jangwook_kim_e31e7291ad98/llm-inference-engines-compared-2026-vllm-vs-sglang-vs-tgi-vs-max-4fpo),
  [vLLM vs SGLang vs LMDeploy](https://dev.to/jaipalsingh/vllm-vs-sglang-vs-lmdeploy-fastest-llm-inference-engine-in-2026-5h04),
  [Baseten, Inference engines](https://www.baseten.co/inference-engineering/book/04-software/inference-engines/),
  [The New Stack, six frameworks for efficient LLM inferencing](https://thenewstack.io/six-frameworks-for-efficient-llm-inferencing/)
- Optimisation techniques: [NVIDIA, Mastering LLM techniques: inference optimisation](https://developer.nvidia.com/blog/mastering-llm-techniques-inference-optimization),
  [Efficient Large Language Models: a survey](https://arxiv.org/pdf/2312.03863)

Not covered by my searches: Bedrock Custom Model Import and 2026 open-weight fine-tuning options, NVIDIA NIM / Triton /
KServe, Google context caching, and Azure's model router. Benchmark figures for serving engines come from secondary
blogs and conflict: verify with your own tests.
