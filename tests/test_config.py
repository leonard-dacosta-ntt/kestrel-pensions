"""Tests for settings: the endpoint works however it is written, every missing variable is reported at once, and the
embedding deployment has a default.
"""

import pytest

from ai_chat_2026_12.config import ConfigError, Settings

BASE = {
    "AZURE_OPENAI_ENDPOINT": "https://x.openai.azure.com/openai/v1",
    "AZURE_OPENAI_API_KEY": "key",
    "AZURE_COMPLETION_MODEL": "chat",
}


def test_endpoint_is_normalised_whatever_the_input():
    for endpoint in (
        "https://x.openai.azure.com",
        "https://x.openai.azure.com/",
        "https://x.openai.azure.com/openai/v1",
        "https://x.openai.azure.com/openai/v1/",
    ):
        s = Settings.from_env({**BASE, "AZURE_OPENAI_ENDPOINT": endpoint})
        assert s.openai_base_url == "https://x.openai.azure.com/openai/v1/"


def test_missing_variables_are_all_reported():
    with pytest.raises(ConfigError, match="AZURE_OPENAI_API_KEY.*AZURE_COMPLETION_MODEL"):
        Settings.from_env({"AZURE_OPENAI_ENDPOINT": "https://x"})


def test_embedding_model_has_a_default_and_can_be_overridden():
    assert Settings.from_env(BASE).embedding_model == "text-embedding-3-small"
    s = Settings.from_env({**BASE, "AZURE_OPENAI_EMBEDDING_DEPLOYMENT": "custom"})
    assert s.embedding_model == "custom"
