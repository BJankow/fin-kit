class LlmUnavailableError(Exception):
    """The LLM could not be asked: no connection, wrong key, no credit, unknown model. Says nothing about the video."""
