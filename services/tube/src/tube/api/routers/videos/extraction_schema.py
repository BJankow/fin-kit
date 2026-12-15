from typing import Any

from tube.clients.llm import InsightDraft


def build_extraction_schema() -> dict[str, Any]:
    """Write the JSON schema a reader fills in, as Tube checks it on saving.

    :returns: InsightDraft's schema, its fields in the order the reader should write them.
    """
    schema = InsightDraft.model_json_schema()
    _forbid_extra_fields(schema)
    return schema


def _forbid_extra_fields(node: Any) -> None:  # noqa: ANN401
    # what Tube's own OpenAI client sends in strict mode; InsightDraft is left as it is, since a change
    # there changes Tube's fingerprint and marks every stored result outdated
    if isinstance(node, dict):
        if node.get("type") == "object":
            node["additionalProperties"] = False
        for value in node.values():
            _forbid_extra_fields(value)
    elif isinstance(node, list):
        for item in node:
            _forbid_extra_fields(item)
