# Documentation

**Start here: [study-guide.md](study-guide.md)**, which says what to read and in what order (code and documents).

| Document | Read it to learn... |
|---|---|
| [study-guide.md](study-guide.md) | **Start here.** A guided path through the code and the documents for an agentic application developer, with exercises and checks |
| [architecture.md](architecture.md) | The programs and protocols, the seven layers, defence in depth, sequence diagrams of the main flows, where state lives, and known limitations |
| [project-structure.md](project-structure.md) | Where every file lives, and where new code should go (with recipes for common changes) |
| [rag-pipeline.md](rag-pipeline.md) | How indexing and retrieval work, Classic vs Agentic RAG, chunking, and tuning |
| [operations.md](operations.md) | Configuration, running, testing, troubleshooting, and what changes for production |
| [agentic-ai-learning-guide.md](agentic-ai-learning-guide.md) | A general study guide to enterprise agentic AI: frameworks, MCP, A2A, registries, HITL, evaluation, security, plus books and courses |
| [agents-vs-microservices.md](agents-vs-microservices.md) | How agent applications differ from traditional microservices, what carries over, and when to use which |
| [agentic-platform-on-aws.md](agentic-platform-on-aws.md) | Running agents on a hyperscaler: AgentCore, Harness vs Runtime, Lambda/ECS/EKS, Terraform, CLI, pipeline, scaling, identity, secrets, OWASP lists, compliance, monitoring, Azure/Google notes |
| [open-ui-standards.md](open-ui-standards.md) | Open UI standards for agents: AG-UI events and interrupts, A2UI, MCP Apps, ACP, how they combine, HITL and security |
| [agentic-ai-stack-layers.md](agentic-ai-stack-layers.md) | The application, agent, inference and model layers explained generically, with AWS, Azure and Google offerings per layer |
| [pension-assistant-plan.md](pension-assistant-plan.md) | **Primary hackathon plan** (BUILT, with run instructions and status): pension management assistant with RAG, tools, MCP, A2A and human confirmation, using only the existing `.env` |
| [pension-assistant-llm-usage.md](pension-assistant-llm-usage.md) | **How the language model is used**: the three places, what it decides versus what code decides, one request step by step, measured token and cycle usage, safety if it is wrong, failures, testing, swapping models |
| [pension-assistant-tools-and-code-map.md](pension-assistant-tools-and-code-map.md) | **Tool inventory and code map**: every local and MCP tool, what a local tool is, what is deliberately not a tool, the guard, folder map, where state lives, where to change what |
| [hackathon-support-desk-plan.md](hackathon-support-desk-plan.md) | Fallback plan: refund resolution desk (same architecture, different domain) |
| [pension-assistant-requirements.md](pension-assistant-requirements.md) | **Primary use case requirements**: rules, mock data, scenarios S1 to S5, edge tests, contracts, UI, acceptance tests |
| [hackathon-support-desk-requirements.md](hackathon-support-desk-requirements.md) | Fallback use case requirements (refund desk) |
| [decisions.md](decisions.md) | Why the key design choices were made (short architecture decision records) |

New to the project? Read `study-guide.md`, which lists the documents in reading order.
Want to understand the RAG itself? Read `rag-pipeline.md`.
