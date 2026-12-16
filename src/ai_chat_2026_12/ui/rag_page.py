"""Agentic RAG page: upload a PDF, then ask questions about it.

This module only handles Streamlit concerns (widgets and session state). All the
real work lives in `ai_chat_2026_12.rag`.
"""

import logging

import streamlit as st

from ai_chat_2026_12.bootstrap import get_rag
from ai_chat_2026_12.clients import get_openai_client
from ai_chat_2026_12.config import get_settings
from ai_chat_2026_12.rag import classic
from ai_chat_2026_12.rag.agent import build_agent
from ai_chat_2026_12.rag.service import RagService
from ai_chat_2026_12.ui import theme
from ai_chat_2026_12.ui.components import clear_button, explain_failure, render_history, render_message

# session_state keys (Streamlit reruns the script on every interaction, so anything
# that must survive lives in session_state)
log = logging.getLogger("rag.ui")

INDEXED_FILE = "rag_indexed_file"
MESSAGES = "rag_messages"
AGENT = "rag_agent"

MODES = ["Agentic RAG", "Classic RAG"]


def render() -> None:
    """The Agentic RAG page: upload a PDF, then ask questions with either the agent or classic RAG."""
    theme.page_width("narrow")
    st.title("📄 Agentic RAG")
    st.caption("Strands agent · Weaviate vector search · PDF upload")

    try:
        rag = get_rag()
    except Exception as e:
        st.error(f"Could not start the vector store: {e}")
        st.stop()

    st.session_state.setdefault(INDEXED_FILE, None)
    st.session_state.setdefault(MESSAGES, [])

    mode = _sidebar()
    _upload(rag)
    if st.session_state[INDEXED_FILE]:
        _vector_entries(rag)
    _chat(rag, mode)


def _reset_conversation() -> None:
    """Start a fresh conversation (the agent forgets the earlier chat)."""
    st.session_state[MESSAGES] = []
    st.session_state.pop(AGENT, None)  # a new agent = fresh memory


def _sidebar() -> str:
    """Sidebar: Clear conversation and the choice between Agentic and Classic RAG. Returns the chosen mode."""
    with st.sidebar:
        st.divider()
        if clear_button("rag_clear"):
            _reset_conversation()
            st.rerun()
        return st.radio(
            "Retrieval mode",
            MODES,
            help="Classic: always retrieve once, then answer. Agentic: the agent "
            "decides when and how often to search, and can refine its query.",
        )


def _upload(rag: RagService) -> None:
    """Handle the PDF upload: index it once per new file, then reset the conversation."""
    uploaded = st.file_uploader("Upload a PDF document", type=["pdf"])
    # Index only when a NEW file arrives, so we don't re-embed on every rerun.
    if not uploaded or uploaded.name == st.session_state[INDEXED_FILE]:
        return
    try:
        with st.spinner("Parsing, chunking and indexing…"):
            count = rag.index_pdf(uploaded.getvalue())
    except Exception as exc:  # the embedding service or the vector database failed
        log.exception("Indexing %s failed", uploaded.name)
        st.error(f"Could not index {uploaded.name}. {explain_failure(exc)}")
        return
    if count:
        st.session_state[INDEXED_FILE] = uploaded.name
        _reset_conversation()  # the old conversation was about another PDF
        st.success(f"Indexed {count} chunks from {uploaded.name}.")
    else:
        st.error("No extractable text found (scanned PDF?).")


def _vector_entries(rag: RagService) -> None:
    """Learning/debug view of what is stored in the vector database."""
    with st.expander("🔍 Vector store entries"):
        total = rag.count()
        limit = st.number_input("Entries to show", 1, max(total, 1), min(total, 20))
        entries = rag.sample(int(limit))
        rows = [
            {
                "page": e["page"],
                "text": e["text"],
                "dims": len(e["vector"]),
                "vector (first 8)": ", ".join(f"{v:.4f}" for v in e["vector"][:8]) + " …",
                "uuid": e["uuid"],
            }
            for e in entries
        ]
        st.caption(f"{total} chunks stored")
        st.dataframe(rows, width="stretch")
        if entries and st.checkbox("Show full vector of the first entry"):
            st.json(entries[0]["vector"], expanded=False)


def _chat(rag: RagService, mode: str) -> None:
    """The question box and the answers, using the chosen mode."""
    messages: list[dict] = st.session_state[MESSAGES]
    render_history(messages)

    question = st.chat_input("Ask a question about the document")
    if not question:
        return
    if st.session_state[INDEXED_FILE] is None:
        st.warning("Please upload a PDF first.")
        return

    messages.append({"role": "user", "content": question})
    render_message(messages[-1])
    settings = get_settings()

    with st.chat_message("assistant"):
        try:
            with st.spinner("Thinking…"):
                if mode == MODES[0]:
                    if AGENT not in st.session_state:
                        st.session_state[AGENT] = build_agent(rag, settings)
                    answer = str(st.session_state[AGENT](question))
                else:
                    answer = classic.answer(get_openai_client(), settings.chat_model, rag, question, messages[:-1])
                chunks = rag.search_text(question)
        except Exception as exc:  # a timeout, an unreachable service, or a vector database error
            log.exception("The RAG question failed")
            st.session_state.pop(AGENT, None)  # the agent may be half way through a step: start it afresh next time
            answer, chunks = explain_failure(exc), ""
            st.error(answer)
        else:
            st.markdown(answer)
            with st.expander("Retrieved chunks for this question"):
                st.text(chunks)
    messages.append({"role": "assistant", "content": answer, "chunks": chunks})
