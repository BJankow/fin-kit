from enum import StrEnum


class Provider(StrEnum):
    """Who runs the model."""

    CLAUDE = "claude"
    OPENAI = "openai"
    OPENROUTER = "openrouter"
    GEMINI = "gemini"
    LOCAL = "local"
