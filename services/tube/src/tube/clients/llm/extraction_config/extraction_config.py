import hashlib
import json
import tomllib
from pathlib import Path
from typing import Literal, Self

from pydantic import BaseModel, Field

from tube.clients.llm.schemas import InsightDraft


class ExtractionConfig(BaseModel):
    """Everything that shapes the LLM's answer, read from the tracked files beside this one."""

    model: str = Field(..., description="Exact model name.")
    effort: Literal["low", "medium", "high", "xhigh", "max"] = Field(..., description="How hard the model thinks.")
    max_tokens: int = Field(..., description="Longest answer allowed, thinking included.")
    summary_language: str = Field(..., description="Language of everything except quotes.")
    instructions: str = Field(..., description="Instructions with the language filled in.")

    @classmethod
    def load(cls) -> Self:
        """Read model.toml and instructions.md.

        .. note:: The environment is not read on purpose: a commit has to say which model was used.

        :returns: the configuration.
        """
        directory = Path(__file__).parent
        values = tomllib.loads((directory / "model.toml").read_text(encoding="utf-8"))
        instructions = (directory / "instructions.md").read_text(encoding="utf-8")
        return cls(instructions=instructions.replace("{summary_language}", values["summary_language"]), **values)

    @property
    def fingerprint(self) -> str:
        """Hash everything that shapes the answer.

        :returns: 12 characters that change when the model, its settings, the instructions or the JSON fields do.
        """
        # keys are not sorted: the order of the JSON fields shapes the answer too
        content = json.dumps([self.model_dump(), InsightDraft.model_json_schema()])
        return hashlib.sha256(content.encode()).hexdigest()[:12]
