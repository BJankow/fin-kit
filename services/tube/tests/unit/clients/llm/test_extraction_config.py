from pathlib import Path

import pytest

from tube.clients.llm import ExtractionConfig


def test_tracked_files_load() -> None:
    extraction_config = ExtractionConfig.load()
    assert "latest" not in extraction_config.model
    assert f"except quotes in {extraction_config.summary_language}" in extraction_config.instructions
    assert "{" not in extraction_config.instructions


def test_environment_cannot_change_the_model(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    before = ExtractionConfig.load()
    for name in ("MODEL", "TUBE_MODEL", "ANTHROPIC_MODEL", "LLM_MODEL"):
        monkeypatch.setenv(name, "another-model")
    assert ExtractionConfig.load() == before


@pytest.mark.parametrize(
    "change", [{"model": "another"}, {"effort": "low"}, {"instructions": "Shorter."}, {"summary_language": "Polish"}]
)
def test_fingerprint_changes_with_what_shapes_the_result(change: dict[str, str]) -> None:
    extraction_config = ExtractionConfig.load()
    assert extraction_config.fingerprint == ExtractionConfig.load().fingerprint
    assert extraction_config.model_copy(update=change).fingerprint != extraction_config.fingerprint
