# Agent applications vs traditional microservices

Both are distributed systems made of independently deployable parts that talk over a network. The difference is
**who decides what happens next**: in a microservice system, *code you wrote* decides; in an agent system, *a model*
decides at run time. Almost every other difference follows from that.

> This is a conceptual comparison from background knowledge, not a survey of sources. Agent tooling changes quickly,
> so treat specific tool names as examples. See [agentic-ai-learning-guide.md](agentic-ai-learning-guide.md) for the
> protocols and frameworks mentioned here.

## 1. The core difference

|  | Microservices | Agent applications |
|---|---|---|
| **Who decides the control flow** | The developer (code, state machines, workflow definitions) | The LLM, at run time, within limits you set |
| **Behaviour** | Deterministic: same input, same output | Probabilistic: same input can give different paths and results |
| **Interface contract** | Strict schemas (OpenAPI, protobuf); machine-to-machine | Natural language plus schemas; the "caller" reasons about the callee's *description* |
| **Failure mode** | Errors, timeouts, wrong status codes: usually loud | Plausible but wrong answers, wrong tool, loops: often silent |
| **Unit of work** | A request that takes milliseconds to seconds | A task that may take minutes to days, with pauses |

## 2. Side-by-side by concern

### Architecture and decomposition

| | Microservices | Agent applications |
|---|---|---|
| Split by | Business capability / bounded context | Capability *and* reasoning role (planner, researcher, reviewer), or just one agent with many tools |
| Typical unit | Service with its own database | Agent (model + prompt + tools + memory) |
| Orchestration | Choreography (events) or an orchestrator you code (saga, workflow engine) | Orchestrator agent, graph, swarm, or agents-as-tools; the LLM may choose the route |
| Rule of thumb | Split when teams or scaling needs demand it | **Do not split into multiple agents until one agent with good tools fails**; each agent adds cost, latency and failure modes |

### Communication and contracts

| | Microservices | Agent applications |
|---|---|---|
| Protocols | REST, gRPC, message queues, events | **MCP** (agent to tools/data), **A2A** (agent to agent), **AG-UI** (agent to user interface) |
| Discovery | Service registry, DNS, service mesh | MCP registry, A2A **Agent Cards**, agent registries |
| Contract | Versioned schema; breaking changes are explicit | Schema **plus a natural-language description** that the model reads; changing a *description* can change behaviour |
| Caller | Code that knows exactly what it calls | A model that picks among tools by reading descriptions |

An MCP tool is close to a well-described internal API. A2A is closer to asking a colleague than calling an endpoint:
the callee may reason, ask clarifying questions and take a long time.

### State and data

| | Microservices | Agent applications |
|---|---|---|
| State | Database per service, caches, sessions | Conversation, **working memory**, long-term memory, **checkpoints** of a paused run |
| Consistency | Transactions, sagas, idempotency | Rarely transactional: side effects of tool calls need compensation and idempotency keys |
| "Context" | Request headers, a few fields | The **context window** is a scarce, costly resource that must be curated (context engineering) |

### Testing and quality

| | Microservices | Agent applications |
|---|---|---|
| Unit tests | Assert exact outputs | Exact assertions only for tools and glue code |
| Behaviour tests | Contract tests, integration tests, pass/fail | **Evaluations**: datasets, scorers, LLM-as-judge, trajectory checks, scored as *rates* (for example 92% pass) |
| Regression | A failing test is a bug | A small score drop may be noise; repeat runs and compare against a baseline |
| What changes behaviour | Code and config | Code, config, **prompts, tool descriptions, model version, retrieved data** |
| CI gate | All tests green | Eval scores above thresholds, plus code tests |

### Reliability and operations

| | Microservices | Agent applications |
|---|---|---|
| Resilience patterns | Timeouts, retries, circuit breakers, bulkheads | The same, **plus** step/token/spend budgets, loop detection, fallbacks to simpler paths, human escalation |
| Retries | Often safe if idempotent | A retried LLM call may take a different path; a retried *tool* call may repeat a side effect |
| Latency | Milliseconds | Seconds to minutes (several model calls); design for async and streaming |
| Cost model | Compute, memory, storage: fairly predictable | **Per-token and per-call**, highly variable; one runaway loop can cost real money |
| Capacity planning | Requests per second, CPU | Tokens per minute, provider rate limits, model availability |
| Deploys | Blue/green, canary on code | Same, **plus** staged rollout of prompts and model versions, and silent provider-side model updates |

### Observability

| | Microservices | Agent applications |
|---|---|---|
| Signals | Logs, metrics, distributed traces | The same, **plus** prompts, completions, tool calls with arguments, reasoning steps, token usage, cost per task |
| Question answered | "Which service was slow or failed?" | "**Why did the agent do that?**" and "was the answer any good?" |
| Standards | OpenTelemetry | OpenTelemetry with GenAI conventions; trace viewers that show the whole trajectory |
| Debugging | Reproduce with the same request | Often non-reproducible: need **recorded traces** and replay |

### Security

| | Microservices | Agent applications |
|---|---|---|
| Trust boundary | Network, authentication, authorisation | Same, **plus the model itself is a confusable deputy** that reads untrusted text |
| Main new threat | (Injection of data into code, such as SQL injection) | **Prompt injection**: instructions hidden in documents, web pages, tool output or other agents' messages |
| Permissions | Service identity, RBAC | Must carry the **end user's** identity through agents and tools; least-privilege tools; scoped, short-lived tokens |
| Supply chain | Dependencies, images | Dependencies **plus** third-party MCP servers, tools, prompts and models loaded at run time |
| Safeguards | WAF, validation, secrets management | Guardrails, human approval for risky actions, sandboxed execution, egress limits, audit of every tool call |

The OWASP *Top 10 for Agentic Applications (2026)* is the agent-specific counterpart to the classic OWASP Top 10.

### Humans in the loop

| | Microservices | Agent applications |
|---|---|---|
| Humans | Operators and end users; humans rarely inside a request | **Part of the runtime**: approve actions, edit arguments, supply missing input, take over |
| Mechanism | Manual-approval steps in a workflow engine (a special case) | Pause, persist, wait hours or days, resume (interrupts and checkpoints) |
| UX | Standard forms and screens | Chat, approval cards, generative UI, streaming progress |

### Governance and organisation

| | Microservices | Agent applications |
|---|---|---|
| Catalogue | Service catalogue, API gateway | Registry of agents and MCP servers with owner, skills, status and approval |
| Ownership | A team owns a service | A team owns an agent, **and a model's behaviour is a shared dependency** |
| Change control | Code review, release process | Code review **plus** prompt review and eval review; model upgrades need re-evaluation |
| Compliance | Data protection, audit | The same, **plus** AI regulation, explainability, model risk management |

## 3. What carries over unchanged

Agent systems are still distributed systems. These fundamentals apply directly, and ignoring them is the most common
reason agent projects struggle in production:

- Idempotency and exactly-once *effects* for anything with side effects
- Timeouts, retries with backoff, circuit breakers, rate limits and backpressure
- Durable queues and **durable execution** for long-running work
- API gateways, authentication and authorisation, secrets management
- Versioned, documented contracts
- Observability, SLOs and incident response
- Infrastructure as code, CI/CD, canary and rollback
- Multi-tenancy and data isolation

*Designing Data-Intensive Applications* is as relevant to agents as to microservices.

## 4. Microservices tooling you will keep using

Most of the platform tooling you already know still applies, because agents are ordinary services that happen to
call a model. The table shows the tool category, familiar examples, how it is used for agents, and what is missing.

> Tool names are examples from my background knowledge, not a survey or recommendation, and the AI-specific products
> in the last column change fast. Check current versions before choosing.

### Runtime and delivery

| Category | Familiar tools | Use with agents | Gap to fill |
|---|---|---|---|
| **Containers and orchestration** | Docker, Kubernetes, ECS, Cloud Run, Lambda | Package and run agents, MCP servers and A2A agents exactly like any service | Long-running, paused tasks do not fit a request/response timeout; sandboxes for agent-run code need stronger isolation (gVisor, Firecracker microVMs) |
| **Infrastructure as code** | Terraform, Pulumi, CloudFormation, Helm | Provision everything, including model endpoints, vector stores and queues | Treat prompts and model versions as deployable config too |
| **CI/CD and GitOps** | GitHub Actions, GitLab CI, Jenkins, Argo CD, Flux | Build, test, deploy and roll back agents | Add **evaluation gates** to the pipeline (see testing below) |
| **Progressive delivery and feature flags** | Argo Rollouts, Flagger, LaunchDarkly, Unleash | Canary a new prompt or model on a fraction of traffic; instant kill switch | Decide success from eval scores and cost, not just error rate |
| **Artifact registries and supply chain** | Container registries, SBOMs, Sigstore, Dependabot | Version and sign agent images and MCP servers | Third-party MCP servers and tool descriptions are a new supply-chain surface |

### Networking and traffic

| Category | Familiar tools | Use with agents | Gap to fill |
|---|---|---|---|
| **API gateway** | Kong, Apigee, AWS API Gateway, Azure API Management, NGINX, Envoy | Authentication, rate limits, quotas and audit in front of agents and MCP servers | Limits in **tokens and cost**, not only requests per second |
| **Service mesh** | Istio, Linkerd, Consul | mTLS, retries, timeouts, traffic policy between agents and services | Meshes do not understand prompts or tool calls |
| **LLM / AI gateway** (new, built on the above) | LiteLLM proxy, Kong AI Gateway, Envoy AI Gateway, Portkey, cloud-native equivalents | One place for model routing, fallbacks, caching, spend budgets, guardrails and logging | Newer and less standardised |
| **MCP / agent gateways** (new) | Several vendors and open-source projects | Central authentication, policy and audit for MCP traffic | Early; check maturity and the current MCP spec revision |
| **Load balancing and DNS** | Cloud load balancers, Envoy, HAProxy | Scale stateless MCP servers (easier since the 2026-07-28 stateless MCP revision) | Streaming responses and long-lived connections need tuned timeouts |

### Messaging, state and long-running work

| Category | Familiar tools | Use with agents | Gap to fill |
|---|---|---|---|
| **Message brokers and streams** | Kafka, RabbitMQ, SQS/SNS, Pub/Sub, NATS | Trigger agents from events; decouple agents; buffer bursts to respect rate limits | Idempotency keys so a replayed event does not repeat a side effect |
| **Workflow and durable execution engines** | Temporal, AWS Step Functions, Azure Durable Functions, Airflow, Camunda | Run agent steps as durable activities; human-approval waits of days; retries and timeouts | Often a **better foundation than framework checkpoints** for critical flows; agent frameworks are catching up |
| **Databases** | PostgreSQL, MySQL, DynamoDB, MongoDB | Conversation history, checkpoints, audit logs, application data | Add vector search: pgvector in PostgreSQL, or a dedicated store (Weaviate, Qdrant, Pinecone, OpenSearch) |
| **Caching** | Redis, Memcached, CDN | Cache embeddings, tool results and **prompt/response caches** | Semantic caching is new and risks stale or wrong answers |
| **Object storage** | S3, Blob Storage, GCS | Uploaded documents, artifacts, trace payloads | Retention and privacy rules for stored prompts and files |

### Observability

| Category | Familiar tools | Use with agents | Gap to fill |
|---|---|---|---|
| **Instrumentation standard** | OpenTelemetry | Same SDKs and collectors; GenAI semantic conventions for model and tool spans; Strands, LangChain and others emit OTel | Conventions are still evolving |
| **Metrics and dashboards** | Prometheus, Grafana, Datadog, CloudWatch, Azure Monitor | Latency, error rate, token use, cost per task, tool-failure rate | New SLIs: task success rate, groundedness, human-override rate |
| **Tracing backends** | Jaeger, Tempo, Zipkin, Datadog APM | Distributed traces across agents and tools | A generic trace viewer shows spans but not **why** the model chose a step |
| **Logging** | ELK/OpenSearch, Loki, Splunk | Structured logs with trace IDs | Prompts and outputs may contain personal data: redact and set retention |
| **LLM observability** (new) | Langfuse, LangSmith, Arize Phoenix, MLflow, Braintrust | Prompt/response/trajectory viewing, datasets, evaluation | Complements, not replaces, your existing APM |
| **Alerting and on-call** | PagerDuty, Opsgenie, Alertmanager | Page on budget breach, loop detection, error spikes | New alert types (cost anomalies, quality drops) |

### Security, identity and governance

| Category | Familiar tools | Use with agents | Gap to fill |
|---|---|---|---|
| **Identity and access** | OAuth 2.x/OIDC, Keycloak, Okta, Entra ID, Auth0, IAM roles | User login, service identity, **token exchange** so the agent acts *as the user* with scoped tokens; MCP remote servers use OAuth | Treating the agent as its own managed identity (for example Entra Agent ID) is newer |
| **Secrets management** | Vault, AWS Secrets Manager, Azure Key Vault | Model API keys, tool credentials | Never put secrets in prompts or tool descriptions |
| **Policy as code** | Open Policy Agent (OPA), Cedar, Kyverno | Authorise tool calls and agent-to-agent calls by policy | Policies about *content* and intent need guardrail tooling too |
| **WAF and input validation** | Cloud WAFs, schema validators | Validate tool arguments and API inputs | Cannot detect prompt injection reliably; add guardrails and approvals |
| **Scanning** | SAST/DAST, container and dependency scanners, Snyk, Trivy | Scan agent code and images | Add red-team suites for prompt injection and tool poisoning |
| **Audit** | SIEM, immutable log storage | Record prompts, tool calls, approvals and identities | Much more data per action than in typical services |
| **Service catalogue and ownership** | Backstage, OpsLevel, Cortex | Register agents and MCP servers with owners, status and docs | Add skills, tool lists and approval state (see agent registries) |

### Testing and resilience

| Category | Familiar tools | Use with agents | Gap to fill |
|---|---|---|---|
| **Unit and integration tests** | pytest, JUnit, Jest, Testcontainers | Test tools, parsing, retrieval and glue code (as in this repo's `tests/`) | Cannot assert exact model output |
| **Contract testing** | Pact, OpenAPI diff tools, Schemathesis | Keep MCP tool schemas and A2A contracts stable | A **description change** can alter behaviour without breaking the schema |
| **Load and performance** | k6, Locust, JMeter, Gatling | Measure throughput, latency, rate-limit behaviour | Load tests cost real money against a paid model; use mocks or recorded responses |
| **Chaos engineering** | Chaos Mesh, Gremlin, Litmus | Inject tool failures, timeouts and slow models to see how agents recover | Also test "tool returns garbage" and "provider returns 429" |
| **Resilience libraries** | Resilience4j, Polly, Tenacity, retry middleware | Timeouts, retries, circuit breakers around model and tool calls | Add step, token and spend budgets |
| **Evaluation** (new) | DeepEval, agentevals, Ragas, Inspect AI, promptfoo | Behaviour regression for agents | Has no microservices equivalent; see the learning guide |

## 5. What the existing tooling does *not* cover

These are the real gaps that justify AI-specific tooling:

1. **Evaluating non-deterministic quality**: scorers, datasets, judges, trajectory checks.
2. **Understanding *why* a step happened**: prompt and reasoning visibility, not just spans and latency.
3. **Cost governance per task**: token budgets, model routing, caching of model calls.
4. **Content-level security**: prompt-injection detection, output filtering, PII redaction.
5. **Tool and agent discovery for a model**: MCP and A2A registries, descriptions the model can read.
6. **Human approval with persisted agent state**: pausing, notifying and resuming (though workflow engines are a good
   base for this).
7. **Prompt and model lifecycle**: versioning, review and staged rollout of non-code artefacts.

A practical stance: **extend your existing platform before buying a new one.** Add OpenTelemetry GenAI spans to the
tracing you have, an eval stage to the CI you have, a token budget to the gateway you have, and a durable workflow
engine for human approval. Add AI-specific products only where those extensions are not enough.

## 6. What is genuinely new

1. **Non-determinism is the default.** You manage it with evaluation, constraints and fallbacks, not by eliminating it.
2. **Prompts, tool descriptions and models are production artefacts.** They need version control, review, testing and
   rollout, like code.
3. **The "client" reasons.** Descriptions are part of the API. Clear tool names and docstrings are as important as
   schemas.
4. **Cost scales with thinking, not just traffic.** Budget per task, not just per request.
5. **Silent failure.** A wrong answer looks like a right one. You need evaluation and sampling of real traces.
6. **Instructions and data share a channel.** Anything the model reads can attack it.
7. **Autonomy is a dial.** Choosing how much freedom to give, and when to require a human, is a core design decision.

## 7. Mapping: microservice concept to agent concept

| Microservice concept | Agent-world counterpart |
|---|---|
| Service | Agent |
| REST / gRPC endpoint | MCP tool (agent to tool) or A2A skill (agent to agent) |
| OpenAPI spec | Tool schema + description; Agent Card |
| Service registry / catalogue | MCP registry, agent registry |
| API gateway | Agent gateway: authentication, rate limits, audit, policy |
| Saga / workflow engine | Graph orchestration with checkpoints (for example LangGraph, Strands Graph) |
| Event-driven choreography | Swarm / handoffs between agents |
| Circuit breaker, rate limit | Step, token and spend budgets; loop guards |
| Contract tests | Evaluation suites and trajectory tests |
| Feature flags, canary | Staged rollout of prompts and models, gated by eval scores |
| Distributed tracing | Traces of prompts, tool calls and reasoning across agents |
| Manual-approval step | HITL interrupt with a persisted checkpoint |
| Service mesh mTLS and identity | Agent identity, end-user delegation, scoped tokens |
| WAF / input validation | Guardrails and prompt-injection defences |

## 8. How to choose

Use ordinary services and workflows when:

- The steps are known and stable
- You need guaranteed, repeatable results (payments, compliance steps)
- Latency and unit cost matter
- The input is structured

Add an agent when:

- The task is open-ended or the steps depend on what is found along the way
- Inputs are unstructured (documents, emails, conversations)
- A rule-based version would need thousands of branches
- A wrong answer is recoverable, or a human reviews the result

Most real systems are **hybrids**: deterministic microservices do the reliable work; agents handle the fuzzy parts
(understanding a request, choosing among services, drafting, summarising) and call those services as **tools** through
MCP. A good default is a **workflow with an agent inside one step**, rather than an agent with unrestricted control.

```mermaid
flowchart LR
    U[User request] --> A["Agent<br/>understands, plans, decides"]
    A -->|MCP tool call| S1[Orders service]
    A -->|MCP tool call| S2[Inventory service]
    A -->|A2A| B[Partner agent]
    A -->|approval needed| H[Human]
    S1 & S2 --> DB[(Databases)]
```

Here the microservices stay deterministic and testable; the agent is a thin, evaluated, budget-limited layer on top.

## 9. Common mistakes

- **Making everything an agent.** If you can write the steps down, write them down.
- **Treating prompts as config strings** instead of versioned, tested artefacts.
- **Many agents too early.** Each agent boundary adds cost, latency, context loss and failure modes.
- **Skipping evaluation** because the demo worked.
- **Giving the agent the user's full permissions**, or a powerful shared service account.
- **No budgets.** A loop or retry storm becomes a surprise invoice.
- **Ignoring side-effect idempotency**, so a retried tool call double-charges or double-sends.
- **Forgetting that tool output is untrusted** input to the model.
- **Not logging the full trajectory**, so failures cannot be explained afterwards.
