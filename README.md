# AI Chat + Agentic RAG

A Streamlit app with two pages:

- **Chat**: a plain chatbot on an Azure OpenAI model.
- **My pension** (default): a fictional pension assistant demo that combines RAG, tools, MCP, A2A and human confirmation (`scripts/run_demo.sh`; see `docs/pension-assistant-plan.md`).
- **Agentic RAG**: upload a PDF and ask questions about it; the agent searches the PDF first and the web only as a fallback.

See [`docs/`](docs/README.md) for the architecture, project structure, RAG pipeline and operations guide.

## Run it

```bash
poetry install
poetry run pip install "strands-agents[openai]" ddgs   # poetry's resolver hangs on boto3
poetry run streamlit run app.py
poetry run pytest            # tests
```

Copy `.env.example` to `.env` first.

`.env` needs:

```
AZURE_OPENAI_ENDPOINT=...            # https://<resource>.openai.azure.com/openai/v1
AZURE_OPENAI_API_KEY=...
AZURE_COMPLETION_MODEL=...           # chat deployment name
AZURE_OPENAI_EMBEDDING_DEPLOYMENT=text-embedding-3-small
```

Weaviate runs embedded inside the app (data in `.weaviate_data/`), so no container is needed.

## Code layout

```
app.py                      entry point (navigation only)
src/ai_chat_2026_12/
  config.py                 Settings (the only reader of env vars)
  clients.py                OpenAI + Weaviate factories
  bootstrap.py              wires RagService together
  chat/service.py           plain chat
  rag/                      chunking, embeddings, vector store, service, classic, agent, prompts
  ui/                       Streamlit pages and shared components
tests/
docs/
```

## How the RAG is built, step by step

RAG (Retrieval-Augmented Generation) = find the relevant passages first, then let the LLM answer from them.

### Part 1: Indexing (once per PDF)

1. **Upload**: `st.file_uploader` gives the PDF bytes.
2. **Parse**: `pypdf.PdfReader` extracts the text of each page.
3. **Chunk**: `rag/chunking.py` splits each page into ~1000-character chunks.
   It breaks only between sentences and repeats the last ~200 characters at the start of the next chunk
   (overlap), so facts that straddle a boundary are not lost. Each chunk keeps its page number.
4. **Embed**: `rag/embeddings.py` sends the chunks to the embedding model and gets one vector (1536 numbers) per chunk.
   Similar meaning means similar vectors.
5. **Store**: `RagService.index_pdf` writes text + page + vector into a Weaviate collection
   (created by `VectorStore.reset` with the vectorizer set to `none`, because we supply the vectors).

### Part 2: Classic RAG (retrieve, then generate)

1. Embed the question with the same embedding model.
2. `RagService.search` asks Weaviate for the `TOP_K` nearest chunks (`near_vector`).
3. `rag/classic.py` pastes those chunks plus the question into one LLM call and returns the answer.

Retrieval is hard-wired: always exactly one search, using the raw question.

### Part 3: Agentic RAG (the model decides)

1. Wrap retrieval as a tool: `@tool def search_document(query)`.
   The LLM only sees its name, docstring and parameters, so the docstring is the instruction.
2. Add a second tool, `search_web` (DuckDuckGo), as a fallback.
3. Create a Strands `Agent` with both tools and a system prompt that says: search the PDF first,
   retry with a better query if needed, use the web only if the PDF has nothing relevant, and cite sources.
4. Calling `agent(question)` runs a loop: the model picks a tool and a query, Strands runs it and returns
   the result, and the model searches again or writes the final answer.
5. Keep one `Agent` in `st.session_state` so it remembers the conversation across Streamlit reruns.

### RAG vs Agentic RAG

| | Classic RAG | Agentic RAG |
|---|---|---|
| Who decides to search | your code | the LLM |
| Number of searches | always 1 | 0 to many |
| Query used | the raw question | a query the model writes and can refine |
| Other sources (web) | no | yes, via more tools |
| Cost / latency | lower | higher (several LLM calls) |
| Predictability | high | lower |

## Ideas to experiment with

- Change `chunk_size` / `overlap` in `chunk_text`, re-upload, and compare the answers.
- Change `TOP_K` and watch the "Retrieved chunks" expander.
- Ask a vague question in both modes and compare.
- Look at the "Vector store entries" expander to see what is stored.
