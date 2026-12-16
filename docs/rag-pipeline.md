# The RAG pipeline

RAG (Retrieval-Augmented Generation) means: **find the relevant passages first, then let the LLM answer from them.**
An LLM only knows its training data, so to answer questions about *your* document it must be shown the right text.

## Part 1: Indexing (once per PDF)

```mermaid
flowchart LR
    A[PDF bytes] -->|pypdf| B[text per page]
    B -->|chunk_text| C["chunks (text + page)"]
    C -->|embedding model| D["vectors (1536 numbers each)"]
    D --> E[(Weaviate)]
    C --> E
```

Code: `RagService.index_pdf` in `rag/service.py`.

| Step | Code | Detail |
|---|---|---|
| Parse | `chunking.extract_chunks` | `pypdf.PdfReader` extracts text page by page. Scanned PDFs return no text (they would need OCR). |
| Chunk | `chunking.chunk_text` | See below. Each chunk keeps its page number for citations. |
| Embed | `Embedder.embed` | Batches of 64 per API call. |
| Store | `VectorStore.add` | One Weaviate object per chunk: `text`, `page`, plus the vector. |

### Chunking strategy

`chunk_text` is **sentence-aware with overlap**: default 1000 characters per chunk, 200 characters of overlap.

- **Why chunk at all?** A page-sized vector is a blurry average of many topics, and sending whole pages to the LLM is
  slow and costly. Chunks that are too small lose context. About a paragraph is a good compromise.
- **Why sentence-aware?** Cutting every N characters can split a sentence and damage its meaning, so breaks happen
  between sentences. A sentence longer than a whole chunk (PDF text can lack punctuation) is hard-cut.
- **Why overlap?** Related facts often straddle a boundary. Repeating the last ~200 characters at the start of the next
  chunk keeps them together in at least one chunk. If the overlap plus the next sentence would exceed the chunk size,
  the overlap is trimmed so no chunk ever exceeds `chunk_size`.

### What an embedding is

An embedding model maps text to a vector so that texts with similar *meaning* get similar vectors, even with different
words ("who runs the project?" lands near "the team is led by Dr. Okonkwo"). Searching means finding the stored
vectors closest to the question's vector. **The same model must embed both the chunks and the question.**

## Part 2: Retrieval

`RagService.search` embeds the query and asks Weaviate for the `top_k` (default 4) nearest chunks using a
`near_vector` query. Each result is a `Hit(text, page, distance)`, where a smaller distance means more similar.
`search_text` formats the hits as:

```
[Page 7] <chunk text>

[Page 24] <chunk text>
```

The page prefix is what lets the LLM cite `(p. 7)`.

## Part 3: Generation, two ways

### Classic RAG (`rag/classic.py`)

```mermaid
flowchart LR
    Q[question] --> R[retrieve once]
    R --> P["prompt = chunks + question<br/>(+ last 6 messages)"]
    P --> L[one LLM call]
    L --> A[answer]
```

Retrieval is hard-wired: always one search, always using the raw question. Predictable and cheap.

### Agentic RAG (`rag/agent.py`)

```mermaid
flowchart LR
    Q[question] --> L{LLM}
    L -->|"search_document(query)"| S[PDF search]
    S --> L
    L -->|"search_web(query)<br/>only if PDF has nothing"| W[Web search]
    W --> L
    L --> A[answer with citations]
```

The agent is given **tools** and decides what to do:

- `search_document`: searches the PDF (the same `RagService.search_text`).
- `search_web`: DuckDuckGo, as a fallback.

The policy "PDF first, web only if the PDF has nothing relevant, and say which source you used" lives in
`AGENT_PROMPT` (`rag/prompts.py`). The model chooses the tool order; the code does not enforce it.

The model only sees each tool's **name, docstring and parameter descriptions**, so those are instructions to the model.
Poor docstrings produce poor tool use.

### Classic vs Agentic

| | Classic RAG | Agentic RAG |
|---|---|---|
| Who decides to search | the code | the LLM |
| Number of searches | always 1 | 0 to many |
| Search query | the raw question | a query the model writes and can refine |
| Handles vague follow-ups | poorly (searches with the raw words) | better (rewrites the query using the conversation) |
| Extra sources (web) | no | yes, by adding tools |
| Cost and latency | lower | higher (several LLM calls) |
| Predictability | high | lower |

Use Classic when questions are direct and cost matters. Use Agentic when questions are vague, multi-part, or need
several sources.

### Conversation memory

- **Agentic:** the `Agent` object keeps the conversation (`agent.messages`). One agent is stored in `session_state` per
  conversation.
- **Classic:** the last 6 messages are passed with each question. Retrieval still searches with only the latest
  question, so a vague follow-up like "what about the second one?" can retrieve poorly in this mode.

## Tuning

| Knob | Where | Effect |
|---|---|---|
| `chunk_size` | `Settings` | Bigger: more context per chunk, blurrier vectors. Smaller: precise but fragmentary. |
| `chunk_overlap` | `Settings` | More overlap: safer boundaries, more storage and embedding cost. |
| `top_k` | `Settings` | More chunks: higher recall, more tokens and noise. |
| Prompts | `rag/prompts.py` | Controls citation style, refusal behaviour and tool policy. |
| Embedding model | `.env` | Better model: better retrieval. Requires re-indexing. |

After changing chunking or the embedding model, re-upload the PDF.

## Inspecting what is stored

The "Vector store entries" expander on the RAG page shows each chunk with its page, vector size, the first 8 vector
values and its UUID. The "Retrieved chunks" expander under each answer shows what a plain retrieval returns for that
question. Comparing the two with the final answer is the quickest way to debug poor answers: if the right chunk is
not retrieved, fix chunking or the query; if it is retrieved but the answer is wrong, fix the prompt.

## Ideas for improvement

- **Hybrid search** (vector + keyword/BM25) for exact terms such as clause numbers.
- **Reranking** the top 20 hits with a cross-encoder before choosing the best 4.
- **Query rewriting** in Classic mode using the conversation, to fix vague follow-ups.
- **Multiple documents** with per-document filters (store a `source` property).
- **Evaluation set**: fixed questions with expected pages, to measure the effect of every change.
