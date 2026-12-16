# Operations

## Configuration

All configuration is read in `config.py` from environment variables (a `.env` file locally). Copy `.env.example` to
`.env`.

| Variable | Required | Purpose |
|---|---|---|
| `AZURE_OPENAI_ENDPOINT` | yes | e.g. `https://<resource>.openai.azure.com/openai/v1`. The `/openai/v1` suffix is optional; it is normalised. |
| `AZURE_OPENAI_API_KEY` | yes | API key |
| `AZURE_COMPLETION_MODEL` | yes | Name of the **chat deployment** |
| `AZURE_OPENAI_EMBEDDING_DEPLOYMENT` | no | Name of the **embedding deployment** (default `text-embedding-3-small`) |

On Azure, "model" means the name of *your deployment*, not the underlying model. If a name is wrong the API returns
`DeploymentNotFound` (404). Chat and embeddings are separate deployments.

Missing required variables stop the app at start-up with a message listing all of them.

Tuning values (chunk size, overlap, `top_k`, Weaviate ports and version) are fields of `Settings` with defaults.

## Running locally

```bash
poetry install
poetry run pip install "strands-agents[openai]" ddgs     # see "Dependency note"
poetry run streamlit run app.py
```

Open http://localhost:8501.

Weaviate runs **embedded**: the app downloads a Weaviate binary on first use (cached in `~/.cache/weaviate-embedded`),
starts it as a child process on ports 8079 (HTTP) and 50050 (gRPC), and stores data in `.weaviate_data/`.

## Testing and quality

```bash
poetry run pytest          # unit tests; no network or Weaviate needed
poetry run ruff check .    # lint
poetry run ruff format .   # format
```

The tests cover chunking, settings parsing and `RagService` (with fakes). The agent, the Azure calls and the Streamlit
pages are not covered by automated tests; they were verified by running them against real services.

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `DeploymentNotFound` (404) when indexing | The embedding deployment name does not exist on your Azure resource | Set `AZURE_OPENAI_EMBEDDING_DEPLOYMENT` to a deployment that exists |
| `Resource not found` (404) on chat | Using `AzureOpenAI` with a `/openai/v1` endpoint, or a wrong deployment | The app uses the plain `OpenAI` client with `/openai/v1/`; check `AZURE_COMPLETION_MODEL` |
| "Embedded DB did not start because processes are already listening on ports 8079 and 50050" | A Weaviate process outlived a restart | Already handled: `get_weaviate_client` reuses a running instance. If stuck: `pkill -f weaviate-embedded` |
| "Weaviate version ... is not supported" | The Python client needs a newer server | Raise `weaviate_version` in `Settings` (client 4.x needs 1.32+) |
| Web search times out | DuckDuckGo blocked or slow on your network | The agent reports the failure instead of guessing; retry or add another search provider |
| Answers say "not found" for things in the PDF | Wrong chunks retrieved | Open "Retrieved chunks"; tune chunking or `top_k` |
| Image pull from `cr.weaviate.io` fails with an x509 error | A corporate proxy certificate | Not needed with embedded Weaviate. For containers, trust the corporate CA in the VM |
| `toomanyrequests` pulling an image | Docker Hub anonymous rate limit on a shared IP | Log in to Docker Hub, or use embedded Weaviate |

## Dependency note

`strands-agents` depends on `boto3`/`botocore`. With this project's `requires-python = ">=3.15"`, Poetry's resolver
backtracks through hundreds of `botocore` versions and appears to hang. Strands and `ddgs` were therefore installed with
`pip` inside the Poetry environment and added to `pyproject.toml` by hand. **Consequence: `poetry.lock` does not
include them**, so `poetry install` alone will not install them (hence the extra `pip install` above). Fixing this
properly (relaxing `requires-python`, or resolving once in CI) is on the to-do list.

## Towards production

The app is a solid local/prototype architecture. For a production deployment, address these in roughly this order:

1. **Reproducible builds**: repair `poetry.lock`; build a container image; pin versions in CI.
2. **Real vector database**: run Weaviate (or another store) as a service. Only `VectorStore` and
   `clients.get_weaviate_client` change. `weaviate.connect_to_local`/`connect_to_weaviate_cloud` replaces the embedded
   start.
3. **Multi-user support**: today indexing replaces the single collection. Give each user/document its own collection
   or a `document_id` property with query filters, and move conversation state out of process memory.
4. **Secrets**: use a secret manager or managed identity (Entra ID) instead of `.env` and API keys.
5. **Observability**: structured logging with request IDs; trace each question (queries issued, chunks retrieved,
   latency, token usage). Strands supports OpenTelemetry tracing.
6. **Resilience**: timeouts, retries with backoff and a circuit breaker around Azure and web search; surface friendly
   errors.
7. **Quality**: a fixed evaluation set (question, expected page) run in CI to catch retrieval regressions; integration
   tests against a throwaway Weaviate.
8. **Safety**: prompt-injection awareness (documents and web pages are untrusted input to the model), upload size and
   page limits, rate limiting, authentication in front of the app.
9. **Cost control**: caching embeddings per file hash; limit agent tool-call loops; choose a smaller chat model for
   Classic mode.

## Running the pension demo

```bash
scripts/run_demo.sh            # services on 8001, 8002, 8003, then the app (STREAMLIT_PORT to change 8501)
scripts/run_demo.sh --reset    # restore the fictional demo data first
```

| Process | Port | Health check |
|---|---|---|
| Pension service (MCP) | 8001 | `GET /health` |
| Payments service (MCP + bank simulation) | 8002 | `GET /health` |
| Verification agent (A2A) | 8003 | `GET /.well-known/agent-card.json` |
| Streamlit app (also hosts the embedded vector database on 8079/50050) | 8501 | `GET /_stcore/health` |

Logs are written to `.run/`. Extra packages installed with `pip` inside the Poetry environment (Poetry cannot resolve
Strands): `strands-agents[a2a,openai]`, `ddgs`, `fpdf2`, `pytest`, `ruff`; `pyproject.toml` lists them but `poetry.lock`
does not include them.

Troubleshooting: if a page says a service is "Not running", start the script; if the first scenario is slow, the Azure
deployment may be cold, so send a warm-up message before presenting; **Reset demo data** in the sidebar restores state.
