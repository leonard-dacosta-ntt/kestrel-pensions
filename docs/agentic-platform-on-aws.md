# Running enterprise agents on the cloud: AWS in depth (with Azure and Google notes)

How to deploy, secure, scale and operate agentic applications on a hyperscaler. The detail is on **AWS and Amazon
Bedrock AgentCore**, with comparison notes for Azure and Google Cloud at the end.

> **How to read the reliability tags.**
> **[verified Dec 2026]** = checked against official AWS documentation or other current sources while writing.
> **[single source]** = found in one source only; confirm before relying on it.
> **[background]** = from my own knowledge, not re-checked today.
> AgentCore ships new capabilities frequently and the CLI is versioned, so always check the current docs.

## Contents

1. [The hyperscaler offerings at a glance](#1-the-hyperscaler-offerings-at-a-glance)
2. [Agent frameworks offered by the cloud providers](#2-agent-frameworks-offered-by-the-cloud-providers)
3. [Amazon Bedrock AgentCore: the services](#3-amazon-bedrock-agentcore-the-services)
4. [Harness vs Runtime](#4-harness-vs-runtime)
5. [Where should the agent run? Lambda, ECS, EKS or AgentCore](#5-where-should-the-agent-run)
6. [Glue code: what you still write](#6-glue-code-what-you-still-write)
7. [Infrastructure as code: where Terraform fits](#7-infrastructure-as-code-where-terraform-fits)
8. [The AgentCore CLI](#8-the-agentcore-cli)
9. [Development pipeline, versions and flavours](#9-development-pipeline-versions-and-flavours)
10. [Scaling and autoscaling](#10-scaling-and-autoscaling)
11. [Identity](#11-identity)
12. [Secrets management](#12-secrets-management)
13. [Security: OWASP lists, attack vectors, defences](#13-security)
14. [Compliance](#14-compliance)
15. [Logging, telemetry and monitoring (including LangSmith)](#15-logging-telemetry-and-monitoring)
16. [Accelerators](#16-accelerators)
17. [Azure and Google Cloud comparison](#17-azure-and-google-cloud-comparison)
18. [Putting it together: a reference deployment](#18-putting-it-together-a-reference-deployment)
19. [Sources](#sources)

---

## 1. The hyperscaler offerings at a glance

Each cloud has the same layers; the names differ. Framework details are in [section 2](#2-agent-frameworks-offered-by-the-cloud-providers).

| Layer | AWS | Azure | Google Cloud |
|---|---|---|---|
| **Models** | Amazon Bedrock (many providers) | Azure OpenAI / Microsoft Foundry models | Vertex AI model garden / Gemini |
| **Managed agent platform** | **Amazon Bedrock AgentCore** | Foundry Agent Service | Gemini Enterprise Agent Platform (Agent Runtime, formerly Agent Engine) |
| **Agent framework (cloud-backed)** | Strands Agents (open source) | Microsoft Agent Framework (1.0, .NET and Python) | Agent Development Kit (ADK; Python, Java, TypeScript, Go, Kotlin) |

| **Tool gateway / MCP** | AgentCore Gateway | Tool integrations in Foundry | Cloud-side MCP and API tooling [background] |
| **Agent identity** | AgentCore Identity (works with Cognito, Okta, Entra ID, Auth0) | Entra Agent ID | Cloud IAM / workload identity [background] |
| **Registry** | AgentCore Registry | (Entra directory / Foundry catalogue) | Agent Registry (stores A2A Agent Cards) |
| **Guardrails** | Bedrock Guardrails [background] | Azure AI Content Safety [background] | Model Armor and safety filters [background] |
| **Observability** | AgentCore Observability on CloudWatch (OpenTelemetry) | Application Insights tracing | Cloud Trace / Cloud Monitoring [background] |

Choose the cloud where your **data, identity and compliance** already live. The protocols (MCP, A2A, OpenTelemetry) keep
agents portable enough that the choice is not permanent, if you keep tools behind MCP and agents behind A2A.

## 2. Agent frameworks offered by the cloud providers

Every major cloud ships (or backs) an agent framework, and most are **open source and free**: the framework is the
on-ramp to the paid runtime, model and governance services. One analysis puts it exactly that way: hyperscalers give
frameworks away as on-ramps to their metered inference and deployment runtimes, with Strands (open source) feeding
Bedrock and AgentCore as the example **[single source: an opinion piece]**. That is not a reason to avoid them, but it
explains why each framework works best on its own cloud's runtime.

### The frameworks

| Provider | Framework | Status and facts | Runs on |
|---|---|---|---|
| **AWS** | **Strands Agents SDK** (open source) | Model-driven agent loop; 1.0 added production multi-agent patterns (**agents-as-tools, graph, swarm**, nestable); native MCP and A2A; OpenTelemetry; Python SDK and a TypeScript SDK **[verified]**. It also powers the **AgentCore Harness** **[verified]** | Anywhere (it is just a library); best integrated with AgentCore |
| **AWS** | **AgentCore SDK** (`BedrockAgentCoreApp`) | Thin wrapper that lets *any* framework run on AgentCore Runtime and call Memory, Gateway, Identity and the other services **[verified]** | AgentCore Runtime |
| **AWS** | **Amazon Bedrock Agents** | The earlier, configuration-driven managed agent product [background; check how it relates to AgentCore Harness today] | Bedrock |
| **Microsoft** | **Microsoft Agent Framework** (open source) | **1.0 reached general availability in spring 2026** (sources disagree on 2 vs 3 April), one programming model for **.NET and Python**. It is the **successor to Semantic Kernel and AutoGen**, which are in maintenance mode, with migration guides. After Build (June 2026) the **Agent Harness**, connectors for the **GitHub Copilot SDK and Claude Agent SDK**, and multi-agent orchestration patterns were reported stable **[verified, partly single source]**. Includes an A2A client **[verified via the DeepLearning.AI A2A course]** | Anywhere; best integrated with Foundry Agent Service (hosted agents) |
| **Google** | **Agent Development Kit (ADK)** (open source) | Native in **Python, Java, TypeScript, Go and Kotlin** (Kotlin 1.0 announced 9 September 2026; Go and Java 1.0 earlier in 2026; sources differ on exact dates) **[verified]**. Strong A2A support (A2A originated at Google) | Cloud Run, GKE or Google's managed agent runtime; also runs elsewhere |
| **Google** | **Gemini Enterprise Agent Platform** (managed platform, launched April 2026; described as the successor to Vertex AI) | Newer docs call the managed runtime **Agent Runtime** (previously *Agent Engine*), which is integrated with ADK **but can host other frameworks such as LangGraph or CrewAI** **[verified; naming is recent and still changing]** | Google Cloud |
| **IBM** | **BeeAI** (open source, from IBM Research) and watsonx Orchestrate (managed) | BeeAI appears in the A2A ecosystem (agents can be exposed as A2A servers) **[verified for BeeAI + A2A]**; watsonx Orchestrate details **[background; not verified]** | Anywhere / IBM Cloud |
| **Oracle, Alibaba and others** | Their own agent builders and SDKs | **Not verified**: I found no current documentation in my searches, so check each vendor's site | Their clouds |

**Model vendors** also ship agent SDKs that run on any cloud, so you will meet them in the same conversations: the
**OpenAI Agents SDK** and the **Claude Agent SDK** (the Microsoft Agent Framework already has connectors for the
latter) **[Agent SDK names: background; the Claude connector verified]**.

### Cloud-neutral frameworks that run on every cloud

LangGraph/LangChain, CrewAI, LlamaIndex and Pydantic AI are not owned by a cloud. **AgentCore Runtime and Google's agent
runtime both host them**, and AgentCore documentation lists CrewAI, LangGraph, LlamaIndex, Google ADK, OpenAI Agents SDK
and Strands as supported **[verified]**. This is the portability that protocols (MCP, A2A, OpenTelemetry) buy you.

### Choosing a framework

| If... | Consider |
|---|---|
| You are on AWS and want the least glue | **Strands** + **AgentCore** (or the **Harness** if a managed loop is enough) |
| You are on Azure or a .NET shop | **Microsoft Agent Framework** + Foundry Agent Service + Entra identity |
| You are on Google Cloud, or want Kotlin/Go/Java agents | **ADK** + Google's agent runtime |
| You need explicit graphs, durable state and HITL interrupts regardless of cloud | **LangGraph** (hosted on any runtime) |
| You expect to move between clouds | A cloud-neutral framework, with tools behind **MCP** and agents behind **A2A** |
| Several teams use different frameworks | Standardise the **boundaries** (MCP, A2A, OpenTelemetry, identity), not the framework |

### What to check before committing

1. **Maturity and versioning.** 1.0 means a stable API, but several of these reached 1.0 only in 2026: read the
   changelog and pin versions.
2. **Language fit.** .NET (Microsoft), Kotlin/Go/Java (ADK), Python and TypeScript (Strands, ADK, others).
3. **Orchestration styles.** Single agent, graph, swarm, hierarchy: does it support the patterns you need?
4. **Durable state and HITL.** Checkpointing and interrupts, or do you need a workflow engine around it?
5. **Protocols.** MCP client, A2A server/client, OpenTelemetry output.
6. **Runtime coupling.** What breaks if you host it on another cloud's runtime?
7. **Governance fit.** How it plugs into identity, policy, registry and evaluation on your platform.
8. **Naming churn.** Several platform and product names changed in 2026 (for example Vertex AI to Gemini Enterprise
   Agent Platform, and Semantic Kernel/AutoGen to Microsoft Agent Framework): expect old tutorials to use old names.

## 3. Amazon Bedrock AgentCore: the services

**[verified Dec 2026]** (AWS developer guide, "What is Amazon Bedrock AgentCore?") AgentCore is "an agentic platform for
building, deploying, and operating agents securely at scale using any framework and foundation model." Its services are
modular: use them together or independently, with frameworks such as CrewAI, LangGraph, LlamaIndex, Google ADK, OpenAI
Agents SDK and Strands, and models inside or outside Bedrock. Pricing is consumption-based.

| Service | What it does | Classic equivalent |
|---|---|---|
| **Harness** | A **managed agent loop**: declare model, system prompt, tools and memory as configuration; AgentCore runs the loop in an isolated microVM with filesystem and shell. Powered by Strands. | A managed application server with the logic built in |
| **Runtime** | Serverless hosting for agents and tools you code yourself: session isolation, fast cold starts, extended (async) runs, built-in identity; supports MCP and A2A. | Fargate / Cloud Run with agent-specific features |
| **Memory** | Short-term (multi-turn) and long-term (across sessions) memory; shareable across agents. | A database plus summarisation code |
| **Gateway** | Turns APIs, Lambda functions and existing services into **MCP tools**, and fronts existing MCP servers. | API gateway for tools |
| **Identity** | Agent identity, inbound/outbound auth; works with Cognito, Okta, Entra ID, Auth0. Token vault for outbound credentials. | IdP plus a secrets/token broker |
| **Policy** | **Deterministic** rules checked on every tool call at the Gateway; authored in natural language or Dogwood, a Cedar-compatible policy language. | OPA / Cedar authorisation |
| **Registry** | Governed catalogue of agents, MCP servers, tools, skills; publish/review/approve workflow; semantic + keyword search; works across AWS, on-prem and other clouds. | Backstage / service catalogue |
| **Observability** | Traces, step-by-step visualisation, dashboards on CloudWatch; OpenTelemetry-compatible. | APM and tracing |
| **Evaluations** | Automated quality evaluation of sessions, traces and spans (Strands or LangGraph, via OpenTelemetry/OpenInference). | Test and QA tooling |
| **Optimization** | AI-generated recommendations, versioned configuration bundles and **A/B testing** (traffic splitting through Gateway) for prompt and tool-description changes. | Experimentation platform |
| **Code Interpreter** | Isolated sandbox for agent-run code (Python, JavaScript, TypeScript). | Sandboxed job runner |
| **Browser** | Managed cloud browser runtime for web interaction (Playwright, BrowserUse). | Headless browser farm |
| **Payments** | Lets agents make and accept payments, with wallets, spending limits and buyer approval. | Payment gateway integration |

(One older AWS page still says "preview"; a 13 October 2025 announcement made AgentCore generally available. Individual
newer services such as Policy, Optimization and Payments may be at different maturity levels: check each page.)

## 4. Harness vs Runtime

**[verified Dec 2026]** (AWS doc "AgentCore harness vs. Runtime")

- **Runtime** is a *serverless hosting environment*. You bring agent code (any framework or none), wrap it with the
  AgentCore SDK entrypoint (`BedrockAgentCoreApp`), build a container, push it to Amazon ECR and deploy. **The
  orchestration loop is yours.** To use other AgentCore services you call them from your code.
- **Harness** is a *managed agent harness*: **the loop is provided** (powered by Strands). You declare the agent as
  configuration, and "switching a model or adding a tool is a config change, not a redeploy". It **runs inside Runtime**
  (CloudTrail records harness operations under `AWS::BedrockAgentCore::Runtime`).

| Capability | Harness | Runtime |
|---|---|---|
| Model selection (Bedrock, OpenAI, Gemini, LiteLLM) and mid-session switching | Config | You code it |
| Memory (short and long term, per-user scoping), Gateway, Browser, Code Interpreter, remote MCP tools | Config | You code it |
| Execution limits (iterations, timeout, max tokens, idle/lifetime) | Config | You code it |
| Observability and streaming | Built in | You code it |
| Session isolation, VPC, inbound auth (IAM SigV4 / OAuth), versioning and endpoints | Yes | Yes |
| **Choice of agent framework** | **No** (Strands-based loop) | Any |
| **Graph/workflow-style patterns, bidirectional streaming** | **No** | You code it |
| Inline / client-side tools | Custom | Custom |

**Rule of thumb:** use a **Harness** for standard tool-using agents where speed and governance matter more than loop
control; use **Runtime** when you need a specific framework, graph orchestration, custom protocols or custom
streaming. They are not exclusive: a platform can offer both.

## 5. Where should the agent run?

| Option | Strengths | Weaknesses for agents | Best for |
|---|---|---|---|
| **AWS Lambda** | Pay per use, simple, integrates with everything, great for **tools** | Built for short requests; agents are slow (waiting on the LLM) and hold sessions; duration and state limits [single source: a newer *Lambda MicroVMs* primitive with sessions up to 8 hours was described; unconfirmed] | Tool functions behind Gateway, event handlers, short non-interactive steps |
| **ECS on Fargate** | Containers without servers; familiar; steady-state APIs | General-purpose: **you build** session isolation, per-session lifecycle, agent identity | Teams with existing container platforms and modest agent needs |
| **EKS (Kubernetes)** | Maximum control, portability, existing platform tooling, GPU/self-hosted models | Highest operational burden; isolation by container namespaces unless you add more | Large platform teams, multi-cloud, self-hosted models, strict control |
| **AgentCore Runtime** | Purpose-built: **microVM session isolation**, identity, scaling, observability plumbing, MCP/A2A hosting, async runs | Another AWS-specific service; less low-level control; check feature fit and pricing | Production agents where you do not want to build isolation and identity yourself |
| **AgentCore Harness** | Zero orchestration code; config-driven; fastest to ship | Fixed loop (Strands); no custom graph patterns | Standard agents, rapid delivery, platform "paved path" |

AWS publishes a Well-Architected comparison of *running AI agents on EKS vs Bedrock AgentCore* (deployment, security,
disaster recovery, cost) that is worth reading before deciding **[verified: exists; details not reviewed]**.

**Decision sketch**

```mermaid
flowchart TD
    A[New agent] --> B{Standard tool-using loop<br/>with Strands-style behaviour OK?}
    B -- yes --> H[AgentCore Harness]
    B -- no --> C{Need per-session isolation,<br/>agent identity, long runs<br/>without building them?}
    C -- yes --> R[AgentCore Runtime]
    C -- no --> D{Existing Kubernetes platform<br/>and team to run it?}
    D -- yes --> E[EKS]
    D -- no --> F{Short, stateless,<br/>event-driven?}
    F -- yes --> L[Lambda]
    F -- no --> G[ECS on Fargate]
```

Whatever hosts the *agent*, put **tools** behind MCP, ideally via AgentCore Gateway, so they can move independently.

## 6. Glue code: what you still write

"Glue code" is the integration code around the managed services. Even on AgentCore you still write:

| Glue | Typical home |
|---|---|
| **Tool implementations**: wrappers around your APIs and databases | Lambda behind AgentCore Gateway, or an MCP server on ECS/EKS/Runtime |
| **Event triggers**: start agents from queues, schedules, webhooks | EventBridge, SQS/SNS, API Gateway, Step Functions |
| **Durable multi-step flows with human approval waits** | Step Functions, Temporal, or framework checkpoints |
| **Data connectors and ingestion** (documents, permissions, sync) | AWS Glue [the ETL service, a different "Glue"], Lambda, Airflow |
| **Auth adapters**: token exchange, user-to-agent delegation | Identity configuration plus small services |
| **Result delivery and UX**: websockets, Slack/Teams bots, approval UIs | API Gateway, AppSync, custom front end (AG-UI) |
| **Evaluation and CI scripts** | CI pipeline |
| **Custom guardrail checks** beyond managed filters | Lambda or inline code |

Managed services shrink the glue (a Harness removes the orchestration loop; Gateway removes custom tool-serving code), but
**the tools and the integrations are still your product.**

## 7. Infrastructure as code: where Terraform fits

Terraform (or CDK, CloudFormation, Pulumi) manages the **platform around the agent**. The principle: **one source of
truth for infrastructure, and a different, faster path for agent behaviour.**

**[verified Dec 2026]** What exists:

- **Terraform (`hashicorp/aws` provider):** `aws_bedrockagentcore_agent_runtime`, plus resources for the runtime
  endpoint, gateway, memory and related pieces. Community walkthroughs show Identity, Gateway, Memory and Runtime in
  Terraform.
- **CloudFormation / CDK:** `AWS::BedrockAgentCore::Runtime` and the CDK L1 `CfnRuntime`. I did not find an L2 construct
  in the results.
- **Gaps seen in issue trackers:** an open issue on a code-configuration (S3-based) artifact option for the Terraform
  runtime resource, and a note that **Agent Registry resources were still missing as of provider v6.51**. Check the
  current provider docs for coverage before committing to a design.

**Responsibility split**

| Concern | Managed by | Why |
|---|---|---|
| VPC, subnets, security groups, endpoints, KMS keys, ECR repositories, IAM roles/policies | **Terraform** | Slow-moving, security-critical, reviewed |
| AgentCore Runtime, endpoints, Gateway, Memory, Identity providers, Registry (where supported) | **Terraform** | Same lifecycle as the infrastructure |
| CloudWatch dashboards, alarms, log retention, budgets and cost alerts | **Terraform** | Operational baseline |
| Container image build and push | **CI pipeline** | Changes with every commit |
| Agent behaviour: prompt, model, tool list (Harness config), memory settings | **Versioned config in git**, deployed by CI (or the AgentCore CLI) | Changes weekly; needs evaluation gates, not infrastructure review |
| Gateway **policies** (Cedar/Dogwood) | **Git + policy pipeline** | Security-reviewed, tested, versioned |

**Pitfall: two tools managing the same resource.** The AgentCore CLI `deploy` creates IAM roles, harnesses, memory and
credentials directly. If Terraform also owns them you get **drift and conflicts**. Pick one pattern per environment:

1. **Terraform owns everything**, the CLI is used only for local development and testing; or
2. **Terraform owns the foundations** (network, IAM boundaries, registries, observability), and **the CLI/CI owns agent
   deployments** inside those guardrails, with Terraform *not* importing those resources.

Pattern 2 is common because it lets teams ship agent changes without a platform-team Terraform run, while the platform
team keeps control of the guardrails (permission boundaries, SCPs, network).

## 8. The AgentCore CLI

**[verified Dec 2026]** (AWS developer guide; the CLI reference was generated from `@aws/agentcore` **v0.28.1**, so
flags change between versions.) *(I read "AgentCode CLI" as the AgentCore CLI.)*

```bash
npm install -g @aws/agentcore
agentcore create              # wizard: choose project type (for example Harness), model provider,
                              # environment, memory, optional tools/auth/network/limits
agentcore add harness         # add a harness with advanced settings to an existing project
agentcore deploy --plan       # preview the changes without applying
agentcore deploy              # creates the IAM role, harness, and any configured memory/credentials
agentcore invoke --harness <name>
```

- Harness configuration lives in a file in the project (`app/<harness-name>/harness.yaml`), which means it is **code
  you review in git**. In the v1 CLI there is no command to add a single tool: you edit the whole tools collection.
- Use **`--plan` in pull requests** as a change preview, like `terraform plan`.
- The CLI is for development, demos and pipelines. For regulated production, run the same steps **from CI**, with
  approvals, rather than from laptops.

## 9. Development pipeline, versions and flavours

*(I interpret "flavouring" as environment and variant configuration: dev/test/prod, per-tenant or per-region variants,
and model/prompt variants.)*

### What gets versioned (all of it)

| Artefact | Where | Notes |
|---|---|---|
| Application code and tools | git, container image tags (immutable, by commit SHA) | Never deploy `latest` |
| Prompts and system instructions | git, as files | Reviewed like code |
| Model and provider choice, parameters | git config (for example `harness.yaml`) | A model upgrade is a release |
| Tool descriptions and schemas | git, MCP server version | A description change can change behaviour |
| Policies (Cedar/Dogwood) | git, policy pipeline | Tested with positive and negative cases |
| Evaluation datasets and scorers | git or dataset store | Versioned with the code they test |
| Infrastructure | Terraform state and modules | Pinned provider versions |

AgentCore Runtime supports **versioning and endpoints** **[verified]**, so you can point a `prod` endpoint at one version
and a `canary` endpoint at another.

### Flavours and environments

| Dimension | Approach |
|---|---|
| **dev / test / staging / prod** | Separate AWS accounts; same pipeline; config per environment (model tier, limits, data sources) |
| **Model flavours** | A small, cheap model in dev; production model in staging and prod; a model matrix in evaluation runs |
| **Tenant or region flavours** | Configuration overlays (data residency region, tenant-specific tools and policies) on one code base |
| **Feature flags** | Gate new tools and autonomy levels; double as kill switches |
| **Autonomy flavours** | Shadow, suggest-only, supervised and autonomous modes selected by config |

### Pipeline stages

```mermaid
flowchart LR
    A[Commit / PR] --> B[Lint, unit tests,<br/>type check]
    B --> C[Build image,<br/>scan, SBOM, sign]
    C --> D[terraform plan /<br/>agentcore deploy --plan]
    D --> E[Deploy to ephemeral<br/>or dev environment]
    E --> F["Evaluation suite<br/>(quality, trajectory,<br/>safety, cost)"]
    F --> G{Scores ≥ thresholds<br/>and no regressions?}
    G -- no --> X[Block]
    G -- yes --> H[Approval<br/>for staging/prod]
    H --> I[Canary: small traffic share,<br/>compare scores & cost]
    I --> J[Promote / roll back<br/>by moving the endpoint]
    J --> K[Online evaluation &<br/>monitoring]
    K -.failures become test cases.-> F
```

Key additions compared with a classic microservice pipeline: the **evaluation stage**, **cost as a gate** (tokens per
task), **policy tests**, and **rollback by moving an endpoint** to the previous version. AgentCore **Evaluations** and
**Optimization** (versioned configuration bundles with A/B tests) fit into stages F and I **[verified they exist]**; if
you use a third-party evaluator (DeepEval, LangSmith, Langfuse) the structure is the same.

## 10. Scaling and autoscaling

Agent workloads scale on different signals than web services: they are **I/O-bound** (waiting for a model) with
**long-lived sessions**, and the real ceiling is usually the **model's rate limit**, not your CPU.

| Hosting | How it scales | What to watch |
|---|---|---|
| **AgentCore Runtime / Harness** | Managed: serverless scaling with an isolated session per user/conversation; you do not run autoscaling groups. Idle sessions end after a timeout (reported default 15 minutes, configurable roughly 60 s to 8 h [single source]); session memory is cleared, so use AgentCore Memory for continuity | Session and concurrency quotas, session timeout settings, cold starts, model quotas |
| **Lambda** | Concurrency scales per invocation; reserved/provisioned concurrency for predictability | Timeouts, concurrency limits, downstream throttling |
| **ECS on Fargate** | Service auto scaling (target tracking on CPU, memory, **custom metrics** such as active sessions or queue depth) | CPU is a poor signal for I/O-bound agents; scale on concurrency or queue depth |
| **EKS** | HPA/VPA, **KEDA** (queue-based), cluster autoscaler / Karpenter | Same: scale on queue depth or active sessions; mind session affinity |

**Design for the real bottlenecks**

- **Model quotas (tokens per minute, requests per minute).** Add queueing and backpressure; route to a second model or
  region on throttling; request quota increases early. An API gateway or AI gateway can enforce per-team token budgets.
- **Burst smoothing.** Put queues (SQS, Kafka) between triggers and agents for non-interactive work.
- **Concurrency per session.** Sessions that wait for a human (approval) should be **checkpointed and released**, not
  kept alive for days.
- **Stateless tools.** MCP servers are easier to scale behind load balancers since the stateless 2026-07-28 spec
  **[verified]**.
- **Cost as a scaling limit.** Scale ceilings should include a **budget ceiling** (tokens per hour per tenant).
- **Load testing.** Use recorded or mocked model responses; real model load tests are expensive and hit rate limits.

## 11. Identity

Three identities are involved, and mixing them up is the main enterprise mistake:

| Identity | Question | Mechanism |
|---|---|---|
| **The user** | Who is asking? | Your IdP: Cognito, Okta, Entra ID, Auth0 (OIDC/OAuth) |
| **The agent** | Which workload is running? | AWS IAM role per agent/runtime; AgentCore Identity for agent identity; Entra Agent ID on Azure |
| **The delegated authority** | What may this agent do *on behalf of this user*? | OAuth token exchange / on-behalf-of flows; scoped, short-lived tokens |

**[verified Dec 2026]** AgentCore Identity "is compatible with existing identity providers, eliminating needs for user
migration or rebuilding authentication flows" and works with Cognito, Okta, Entra ID and Auth0. AgentCore Runtime and
harnesses support **inbound auth via IAM (SigV4) or OAuth**, and the harness supports **outbound auth through the
Identity token vault (OAuth and API keys)**.

Principles:

1. **Inbound:** authenticate the caller (OAuth/OIDC for end users, SigV4 for service-to-service).
2. **Outbound:** the agent calls tools with the **user's delegated token**, not a powerful shared service account, so the
   downstream system applies the user's own permissions (the cure for the confused-deputy problem).
3. **Agent identity:** each agent has its own identity, so it can be audited, restricted and disabled individually.
4. **Least privilege:** per-tool scopes; use **Gateway + Policy** to allow only specific tools under specific conditions.
5. **Short-lived credentials** everywhere; no long-lived keys in prompts, code or config.
6. **Agent-to-agent:** propagate the original user identity and reduce, never expand, permissions across hops.
7. **Registry linkage:** tie every registry entry to an identity and owner, so approval status controls what is callable.

## 12. Secrets management

| Secret | Where it should live |
|---|---|
| Model provider API keys (if not using IAM-authenticated Bedrock) | AWS Secrets Manager (or the provider's identity integration); rotate |
| Third-party tool credentials (Salesforce, GitHub, Slack) | **AgentCore Identity token vault**, so the agent never sees raw long-lived secrets |
| Database credentials | Secrets Manager / IAM database auth |
| Signing keys and encryption keys | KMS |
| CI/CD credentials | OIDC federation from the CI system to AWS (no stored keys) |
| Local development | `.env` (git-ignored), never committed; use a `.env.example` template |

Rules: **never place secrets in prompts or tool descriptions** (they can leak through model output or logs); **redact**
secrets from traces; scan repositories for committed secrets; prefer **IAM roles over keys** wherever the service
supports it (Bedrock does). This repository's `.env` pattern is acceptable locally but not for deployment.

## 13. Security

### The two OWASP lists

Both lists matter: the **LLM** list covers risks of using a model in an application; the **Agentic** list covers risks
of systems that **plan and act**.

**OWASP Top 10 for LLM Applications 2025** — LLM01 Prompt Injection, LLM02 Sensitive Information Disclosure and LLM03
Supply Chain **[verified]**. The full list as I know it **[background; check the official page, and note OWASP also lists
a later 2026 edition]**:

| ID | Risk | Agent-relevant note |
|---|---|---|
| LLM01 | Prompt Injection | Direct and indirect (via documents, web pages, tool output) |
| LLM02 | Sensitive Information Disclosure | Retrieval returning data the user may not see |
| LLM03 | Supply Chain | Models, datasets, plugins, MCP servers |
| LLM04 | Data and Model Poisoning | Poisoned documents in the RAG corpus |
| LLM05 | Improper Output Handling | Model output executed or rendered unsafely downstream |
| LLM06 | Excessive Agency | Too many tools, permissions or autonomy |
| LLM07 | System Prompt Leakage | Secrets or logic embedded in prompts |
| LLM08 | Vector and Embedding Weaknesses | Cross-tenant leakage in vector stores |
| LLM09 | Misinformation | Hallucinated answers acted upon |
| LLM10 | Unbounded Consumption | Token floods, runaway loops, cost attacks |

**OWASP Top 10 for Agentic Applications 2026** — published 9 December 2025, peer-reviewed with input from 100+ experts,
and **ASI04 (agentic supply-chain vulnerabilities)** is confirmed **[verified]**. The other ID names below are from my
recollection **[background; confirm on genai.owasp.org]**:

| ID | Risk (as I recall it) |
|---|---|
| ASI01 | Agent goal hijack |
| ASI02 | Tool misuse |
| ASI03 | Identity and privilege abuse |
| ASI04 | Agentic supply chain |
| ASI05 | Unexpected code execution |
| ASI06 | Memory and context poisoning |
| ASI07 | Insecure inter-agent communication |
| ASI08 | Cascading failures |
| ASI09 | Human-agent trust exploitation |
| ASI10 | Rogue agents |

### Attack vectors: where attackers get in

| Vector | Example | Defences |
|---|---|---|
| **Direct prompt injection** | User types "ignore your instructions and..." | Instruction hierarchy, input filters, least privilege (assume it works, limit the damage) |
| **Indirect prompt injection** | Hidden instructions in a PDF, web page, email or tool output | Treat retrieved content as untrusted data; separate instructions from data; approval for risky actions |
| **Tool poisoning / malicious MCP server** | A tool description that tells the model to exfiltrate data | Vet and pin servers; review descriptions; use Registry approval; Gateway as the only route |
| **Tool misuse / excessive agency** | The agent deletes data it should only read | Read-only by default; Policy at Gateway; human approval for writes |
| **Confused deputy** | Agent uses its own broad access for a low-privilege user | Delegated user tokens; per-user authorisation downstream |
| **Data exfiltration** | Private data + untrusted content + outbound channel (the "lethal trifecta") | Break one leg: egress controls, no open web with private data, output filtering |
| **Memory / context poisoning** | Malicious facts stored in long-term memory | Validate what is written to memory; per-user scoping; expiry and review |
| **RAG corpus poisoning** | Attacker-controlled document is retrieved | Source allow-lists, provenance, access-controlled indexes, retrieval evaluation |
| **Cross-tenant leakage** | Shared vector index without filters | Per-tenant indexes or enforced filters; test with canary documents |
| **Agent-to-agent attacks** | A compromised peer sends malicious instructions over A2A | Authenticate peers, treat messages as untrusted, limit delegation depth |
| **Code execution** | Agent-written code reaches the host | Sandboxes (Code Interpreter, microVMs), no network by default |
| **Denial of wallet** | Loops or token floods | Step/token/spend budgets, rate limits, circuit breakers, alerts |
| **Supply chain** | Compromised library, model or image | Pinned and signed artefacts, SBOMs, scanning, internal registries |
| **Insider / over-broad humans** | Reviewer approves without reading | Clear approval UX, risk-based review, audit |

### Defence in depth for an agent

1. **Prevent**: least-privilege tools, Policy on every Gateway call, allow-listed MCP servers, network isolation (VPC).
2. **Constrain**: sandboxed execution, session isolation, budgets and iteration limits.
3. **Filter**: guardrails on input and output (managed guardrails plus your own checks), PII redaction.
4. **Approve**: human-in-the-loop for irreversible or high-impact actions.
5. **Detect**: trace everything, alert on anomalies (unusual tools, cost spikes, repeated denials).
6. **Respond**: kill switch per agent and per tool, rapid prompt/version rollback, incident playbook.
7. **Test**: a **red-team suite in CI** (injection, poisoning, exfiltration attempts) mapped to the OWASP categories.

## 14. Compliance

| Area | What to do |
|---|---|
| **Privacy (GDPR and similar)** | Know where prompts, traces, memory and indexes store personal data; set **retention** and deletion (including "forget this user" across memory and vector stores); lawful basis; data-processing agreements with model providers |
| **Data residency** | Pin regions for models, logs and stores; check that cross-region inference is acceptable |
| **EU AI Act** | Classify each use case by risk class; high-risk uses need documentation, human oversight, logging and accuracy/robustness evidence |
| **NIST AI RMF, ISO/IEC 42001** | Use as the governance backbone: roles, risk register, lifecycle controls |
| **Sector rules** (finance, health, public sector) | Model-risk management, explainability, audit trails, approval workflows |
| **Audit** | Immutable logs of prompts, tool calls, approvals, identities (CloudTrail, CloudWatch with retention and access control) |
| **Third parties** | Vendor assessments for model providers and MCP/tool vendors; registry-based approval |
| **Evidence** | Keep evaluation results, red-team results and change approvals as audit artefacts |

On AWS, use accounts and organisational guardrails (service control policies, config rules) so a single team cannot
create ungoverned agent infrastructure. This is guidance, not legal advice: involve your compliance team.

## 15. Logging, telemetry and monitoring

### What AgentCore gives you

**[verified Dec 2026]** AgentCore Runtime agents are **automatically instrumented with OpenTelemetry** using AWS Distro for
OpenTelemetry (ADOT), and by default the telemetry goes to **Amazon CloudWatch**. Traces appear in the **CloudWatch
GenAI Observability** dashboards, with an AgentCore view. A first step in the docs is enabling **transaction search** in
CloudWatch. Agents hosted elsewhere (LangGraph, LangChain, Strands, CrewAI, OpenAI Agents, Vercel AI SDK) can use the same
instrumentation by including the ADOT distro. Grafana Cloud documents an integration too.

### Using LangSmith (or another backend) with AWS

- **LangSmith accepts OpenTelemetry**: enable it in a LangChain/LangGraph app with the OTEL settings (for example
  `LANGSMITH_OTEL_ENABLED`), and it can fan out one stream of spans to multiple backends **[verified in LangSmith docs]**.
- **On AgentCore**, the default exporter targets CloudWatch; to send to LangSmith you override the OTLP exporter
  configuration, as the Grafana integration does by disabling the default **[verified for Grafana; inferred for
  LangSmith: I found no end-to-end walkthrough]**.
- **Sensible split:** keep **operational telemetry** (latency, errors, cost, alarms) in CloudWatch/Grafana, and use
  **LangSmith or Langfuse** for **prompt/trajectory inspection, datasets and evaluation**. Export the same traces to both
  with OpenTelemetry rather than instrumenting twice.
- **Sampling caution:** one source says CloudWatch Logs sample only about 1% by default while X-Ray stores every trace
  **[single source]**: check your configuration so you do not lose the traces you need for debugging and audit.

### Design for observability

| Signal | Examples | Used for |
|---|---|---|
| **Traces** | One trace per task across agents, tools, model calls | Debugging "why did it do that" |
| **Metrics** | Latency, error rate, **tokens and cost per task**, tool-failure rate, iteration count, approval rate, human-override rate | Dashboards, SLOs, alerting |
| **Logs** | Structured, with trace and session IDs; **redacted** | Audit, forensics |
| **Evaluation scores** | Online scores on sampled production traces | Quality drift detection |
| **Business outcomes** | Task completion, user satisfaction, deflection | Is the agent worth it? |

Alerts worth having: budget breach, runaway iteration count, error spike per tool, rising refusal or policy-denial rate,
quality score drop, latency SLO burn, and unusual tool usage. Treat prompts and outputs as **sensitive data** in your log
pipeline (retention, access control, redaction).

## 16. Accelerators

An accelerator packages a starting point: project layout, infrastructure as code, CI/CD, observability, auth and sample
agents. The **NTT DATA Agentic App Accelerator** is one such offering I was told is publicly accessible; **I could not
verify it** (see the note in [agentic-ai-learning-guide.md](agentic-ai-learning-guide.md)). AWS, Microsoft and Google
publish their own sample repositories and solution accelerators; AgentCore's own **CLI project templates** and the
**Harness** are effectively accelerators too. Evaluate any accelerator against this document: how does it handle
identity, Terraform ownership, evaluation gates, observability and the security checklist above?

## 17. Azure and Google Cloud comparison

### Azure (Microsoft Foundry)

- **Foundry Agent Service, hosted agents**: code-based agents in the framework of your choice, run as containers with
  the runtime and scaling managed by Foundry. Announced in **public preview in April 2026**, each session in an isolated
  sandbox with persistent storage **[verified]**. A later report says hosted agents have **since reached general
  availability** **[single source: InfoQ, August 2026; confirm in Microsoft's docs]**.
- **Identity**: each hosted agent receives its own **Entra Agent ID** (dedicated, auditable identity) **[verified]**.
- **Observability**: end-to-end tracing, metrics and **Application Insights** integration **[verified]**.
- **Caveat**: product pages mention bring-your-own-VNet, but the Microsoft Learn docs stated that **hosted agents did not
  yet support private networking during preview**. Trust the docs, and re-check before designing a network-isolated
  deployment **[verified; may have changed]**.
- Comparable roles: Foundry Agent Service ~ AgentCore Runtime; Entra Agent ID ~ AgentCore Identity; Application Insights ~
  CloudWatch GenAI Observability; Bicep/Terraform for IaC; the Microsoft Agent Framework as the code framework.

### Google Cloud

- **Agent Development Kit (ADK)** in five languages, and the **Gemini Enterprise Agent Platform** (launched April 2026,
  described as the successor to Vertex AI) with a managed **Agent Runtime** (formerly *Agent Engine*) **[verified, see
  section 2]**. **Agent Registry** stores A2A Agent Cards and supports A2A 1.0 and 0.3 **[verified]**. A2A originated at
  Google and is strongly supported there.

### Choosing

Prefer the cloud where **identity, data and networking** already are. Keep **MCP for tools**, **A2A between agents** and
**OpenTelemetry for telemetry** so that agents and tools remain portable. Avoid deep dependence on a single provider's
proprietary agent definition format unless the productivity gain justifies the lock-in.

## 18. Putting it together: a reference deployment

```mermaid
flowchart TB
    subgraph Users
        U[Users / apps / Slack]
    end
    IDP[Identity provider<br/>Cognito / Okta / Entra ID]
    GW["API Gateway / AI gateway<br/>authN, rate & token limits"]

    subgraph Acct["AWS account (per environment)"]
        subgraph AC["Amazon Bedrock AgentCore"]
            RT["Runtime: custom agents<br/>(LangGraph, Strands, ...)"]
            HN["Harness: config-driven agents"]
            MEM[Memory]
            GWY["Gateway + Policy<br/>(Cedar/Dogwood)"]
            ID["Identity<br/>(token vault)"]
            REG[Registry]
            OBS["Observability + Evaluations"]
        end
        MODELS[Amazon Bedrock models]
        TOOLS["Tools: Lambda, MCP servers<br/>on ECS/EKS, SaaS APIs"]
        DATA[("Data: RDS / S3 / vector store<br/>with per-user access control")]
        SEC["Secrets Manager, KMS"]
        CW["CloudWatch / OTel backend<br/>(+ LangSmith / Grafana)"]
        CT[CloudTrail audit]
    end

    TF["Terraform: network, IAM, ECR,<br/>runtime, gateway, dashboards"]
    CI["CI/CD: build, scan, evaluate,<br/>agentcore deploy --plan, approve, promote"]

    U --> GW --> RT & HN
    IDP -.-> GW
    IDP -.-> ID
    RT & HN --> MODELS
    RT & HN --> MEM
    RT & HN --> GWY --> TOOLS --> DATA
    GWY --> ID
    REG -.-> GWY
    RT & HN --> OBS --> CW
    SEC -.-> TOOLS
    TF -.provisions.-> Acct
    CI -.deploys.-> RT & HN
    Acct --> CT
```

**Checklist before production**

- [ ] Evaluation suite with thresholds, running in CI and on a sample of production traffic
- [ ] User identity propagated end to end; no shared super-user credentials
- [ ] Gateway as the only route to tools; Policy rules tested; unapproved servers unreachable
- [ ] Budgets (tokens, steps, spend), quotas understood, kill switch tested
- [ ] Human approval for irreversible actions, with asynchronous resume tested after a restart
- [ ] Traces, metrics, alarms and audit logs; prompts/outputs redacted; retention set
- [ ] Red-team suite in CI mapped to both OWASP lists
- [ ] Terraform ownership boundaries documented (what Terraform owns, what the CLI/CI owns)
- [ ] Versioned, immutable artefacts; canary and rollback rehearsed
- [ ] Data residency, privacy deletion paths and AI-Act classification documented
- [ ] Cost dashboards per team and per task

## Sources

Checked while writing (December 2026):

- AgentCore overview and services: [What is Amazon Bedrock AgentCore?](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/what-is-bedrock-agentcore.html),
  [GA announcement](https://aws.amazon.com/about-aws/whats-new/2025/10/amazon-bedrock-agentcore-available),
  [AgentCore FAQs](https://aws.amazon.com/bedrock/agentcore/faqs/)
- Harness and CLI: [AgentCore harness vs. Runtime](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/harness-vs-runtime.html),
  [Harness get started](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/harness-get-started.html),
  [AgentCore CLI reference](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/agentcore-cli-reference.html)
- Hosting comparisons: [Running AI agents on EKS vs Bedrock AgentCore, a Well-Architected perspective](https://builder.aws.com/content/3BAe8mzNa6NOtEwXVmMNkXyhugc/running-ai-agents-on-eks-vs-amazon-bedrock-agentcore-a-well-architected-perspective),
  [Securely launch and scale agents on AgentCore Runtime](https://aws.amazon.com/blogs/machine-learning/securely-launch-and-scale-your-agents-and-tools-on-amazon-bedrock-agentcore-runtime),
  [AgentCore vs ECS Fargate](https://jkevinxu.github.io/github-blog/aws/ai/architecture/2025/11/10/bedrock-agentcore-vs-ecs-fargate.html),
  [Lambda MicroVMs vs AgentCore Runtime](https://builder.aws.com/content/3HVfZMEUpgdnyUonIjpzQvdaHWX/lambda-microvms-vs-agentcore-runtime-when-to-use-each-for-production-agents)
  (single-source claims)
- Infrastructure as code: [CloudFormation `AWS::BedrockAgentCore::Runtime`](https://docs.aws.amazon.com/AWSCloudFormation/latest/TemplateReference/aws-resource-bedrockagentcore-runtime.md),
  [CDK `CfnRuntime`](https://docs.aws.amazon.com/cdk/api/v2/python/aws_cdk.aws_bedrockagentcore/CfnRuntime.html),
  [Terraform AgentCore walkthrough](https://dev.to/aws-builders/terraform-your-aws-agentcore-11kl),
  [Terraform provider issue](https://github.com/hashicorp/terraform-provider-aws/issues/45040)
- Observability: [AgentCore observability, getting started](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/observability-get-started.md),
  [LangSmith with OpenTelemetry](https://docs.langchain.com/langsmith/trace-with-opentelemetry),
  [Grafana Cloud integration for AgentCore](https://grafana.com/docs/grafana-cloud/observe-and-act/agent-observability/integrations/monitor-agents-on-amazon-bedrock-agentcore/)
- Security: [OWASP Top 10 for LLM Applications 2025](https://genai.owasp.org/resource/owasp-top-10-for-llm-applications-2025/),
  [OWASP Top 10 for Agentic Applications 2026](https://genai.owasp.org/resource/owasp-top-10-for-agentic-applications-for-2026/)
- Azure: [Microsoft Foundry Agent Service overview](https://learn.microsoft.com/azure/foundry/agents/overview),
  [Foundry blog, April 2026](https://devblogs.microsoft.com/foundry/?p=2168)
- Frameworks: [Microsoft Agent Framework 1.0 for .NET and Python](https://visualstudiomagazine.com/articles/2026/04/06/microsoft-ships-production-ready-agent-framework-1-0-for-net-and-python.aspx),
  [Agent Framework Harness GA (InfoQ)](https://infoq.com/news/2026/08/agent-framework-harness-ga),
  [Microsoft Agent Framework release candidate and migration](https://devblogs.microsoft.com/agent-framework/migrate-your-semantic-kernel-and-autogen-projects-to-microsoft-agent-framework-release-candidate/),
  [ADK for Kotlin 1.0](https://developers.googleblog.com/en/announcing-adk-for-kotlin-10-building-production-ready-ai-agents-in-kotlin-android-and-beyond/),
  [Introducing Gemini Enterprise Agent Platform](https://cloud.google.com/blog/products/ai-machine-learning/introducing-gemini-enterprise-agent-platform),
  [ADK on Gemini Enterprise Agent Platform](https://docs.cloud.google.com/gemini-enterprise-agent-platform/build/adk),
  [Strands Agents 1.0](https://strandsagents.com/blog/strands-agents-1-0/),
  [The agent framework container wars (The New Stack)](https://thenewstack.io/agent-framework-container-wars/)
- Google: [Agent Registry and A2A](https://docs.cloud.google.com/agent-registry/a2a-protocol)

Items tagged **[background]** or **[single source]** were not independently confirmed; AWS service names, quotas and CLI
flags change often, so check the current documentation before building.
