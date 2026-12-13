from tube.build_app import build_app
from tube.clients.llm import Settings as LlmSettings
from tube.db import Settings as DbSettings
from tube.settings import Settings

# pydantic fills the fields from the environment and the secret files
app = build_app(Settings(), DbSettings(), LlmSettings())
