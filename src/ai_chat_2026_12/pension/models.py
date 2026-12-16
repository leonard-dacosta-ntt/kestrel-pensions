"""One place that builds the language model used by the assistant and the verification agent (Azure OpenAI from .env)."""

from __future__ import annotations

from strands.models.openai_responses import OpenAIResponsesModel

from ai_chat_2026_12.config import get_settings


def build_model(show_reasoning: bool = False) -> OpenAIResponsesModel:
    """The language model every agent uses: Azure OpenAI through the OpenAI-compatible endpoint, with the timeouts
    and retries from config.py. With `show_reasoning` the model also sends a short summary of its thinking, which the
    page streams so the member sees something while the model works out its next step.
    """
    s = get_settings()
    return OpenAIResponsesModel(
        client_args={"api_key": s.api_key, "base_url": s.openai_base_url, **s.http_options()},
        model_id=s.chat_model,
        **({"params": {"reasoning": {"summary": "auto"}}} if show_reasoning else {}),
    )
