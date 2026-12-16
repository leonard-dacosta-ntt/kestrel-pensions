"""Agentic RAG: an LLM agent with two tools, deciding for itself how to search."""

from __future__ import annotations

from ddgs import DDGS
from strands import Agent, tool
from strands.models.openai_responses import OpenAIResponsesModel

from ai_chat_2026_12.config import Settings
from ai_chat_2026_12.rag.prompts import AGENT_PROMPT
from ai_chat_2026_12.rag.service import RagService

WEB_RESULTS = 5


def make_tools(rag: RagService) -> list:
    """Build the agent's tools. They close over `rag`, so no globals are needed.

    The LLM never sees this code, only each tool's name, docstring and parameter
    descriptions, so the docstrings are instructions to the model.
    """

    @tool
    def search_document(query: str) -> str:
        """Search the uploaded PDF and return the most relevant chunks with page numbers.

        Args:
            query: A natural-language search query describing the information needed.
        """
        return rag.search_text(query)

    @tool
    def search_web(query: str) -> str:
        """Search the public web. Use ONLY when search_document found nothing relevant.

        Args:
            query: A concise web search query.
        """
        # Errors are returned as text so the agent can explain the failure.
        try:
            hits = DDGS().text(query, max_results=WEB_RESULTS)
        except Exception as e:
            return f"Web search failed: {e}"
        if not hits:
            return "No web results found."
        return "\n\n".join(f"{h['title']}\n{h['body']}\n{h['href']}" for h in hits)

    return [search_document, search_web]


def build_agent(rag: RagService, settings: Settings) -> Agent:
    """Create an agent. It remembers the conversation (agent.messages), so keep ONE
    instance per user session and create a new one to start a fresh conversation."""
    model = OpenAIResponsesModel(
        client_args={"api_key": settings.api_key, "base_url": settings.openai_base_url, **settings.http_options()},
        model_id=settings.chat_model,
    )
    return Agent(
        model=model,
        tools=make_tools(rag),
        system_prompt=AGENT_PROMPT,
        callback_handler=None,  # don't print progress to the terminal
    )
