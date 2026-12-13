from typing import Any

import pytest

from tube.clients.llm import (
    ClaudeClient,
    ExtractionConfig,
    MissingApiKeyError,
    OpenaiClient,
    Settings,
    build_llm_client,
)
from tube.enums import Provider


def build_settings(**keys: Any) -> Settings:  # noqa: ANN401
    return Settings(local_llm_url="http://local:1234/v1", _secrets_dir=[], **keys)


@pytest.fixture(autouse=True)
def no_keys_around(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "OPENROUTER_API_KEY", "GEMINI_API_KEY"):
        monkeypatch.delenv(name, raising=False)


@pytest.mark.parametrize(
    ("provider", "name", "client_type"),
    [
        (Provider.CLAUDE, "anthropic_api_key", ClaudeClient),
        (Provider.OPENAI, "openai_api_key", OpenaiClient),
        (Provider.OPENROUTER, "openrouter_api_key", OpenaiClient),
        (Provider.GEMINI, "gemini_api_key", OpenaiClient),
    ],
)
def test_only_the_chosen_provider_needs_its_key(
    extraction_config: ExtractionConfig, provider: Provider, name: str, client_type: type
) -> None:
    extraction_config = extraction_config.model_copy(update={"provider": provider})
    assert isinstance(build_llm_client(build_settings(**{name: "secret"}), extraction_config), client_type)
    for settings in (build_settings(), build_settings(**{name: ""})):
        with pytest.raises(MissingApiKeyError, match=name):
            build_llm_client(settings, extraction_config)


def test_local_needs_no_key(extraction_config: ExtractionConfig) -> None:
    extraction_config = extraction_config.model_copy(update={"provider": Provider.LOCAL})
    assert isinstance(build_llm_client(build_settings(), extraction_config), OpenaiClient)
