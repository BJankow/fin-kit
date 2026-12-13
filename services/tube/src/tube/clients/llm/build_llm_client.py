from datetime import timedelta

from anthropic import AsyncAnthropic
from openai import AsyncOpenAI
from pydantic import SecretStr

from tube.enums import Provider

from .claude_client import ClaudeClient
from .exceptions import MissingApiKeyError
from .extraction_config import ExtractionConfig
from .llm_client import LlmClient
from .openai_client import OpenaiClient
from .settings import Settings

# a local model can take many minutes for one video
_timeout = timedelta(minutes=30)


def build_llm_client(settings: Settings, extraction_config: ExtractionConfig) -> LlmClient:
    """Build the client of the provider chosen in model.toml.

    :param settings: keys and the local server's address.
    :param extraction_config: provider, model, settings and instructions.
    :returns: the client.
    :raises MissingApiKeyError: when the provider needs a key and there is none.
    """
    match extraction_config.provider:
        case Provider.CLAUDE:
            api_key = _require(settings.anthropic_api_key, "anthropic_api_key")
            return ClaudeClient(AsyncAnthropic(api_key=api_key), extraction_config)
        case Provider.OPENAI:
            api_key, base_url = _require(settings.openai_api_key, "openai_api_key"), "https://api.openai.com/v1"
        case Provider.OPENROUTER:
            api_key = _require(settings.openrouter_api_key, "openrouter_api_key")
            base_url = "https://openrouter.ai/api/v1"
        case Provider.GEMINI:
            api_key = _require(settings.gemini_api_key, "gemini_api_key")
            base_url = "https://generativelanguage.googleapis.com/v1beta/openai/"
        case Provider.LOCAL:
            # the SDK wants some key; local servers ignore it
            api_key, base_url = "none", settings.local_llm_url
    openai = AsyncOpenAI(api_key=api_key, base_url=base_url, timeout=_timeout.total_seconds())
    return OpenaiClient(openai, extraction_config)


def _require(api_key: SecretStr | None, name: str) -> str:
    if api_key is None or not api_key.get_secret_value():
        raise MissingApiKeyError(name)
    return api_key.get_secret_value()
