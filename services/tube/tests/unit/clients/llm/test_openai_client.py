import asyncio
import json
from datetime import date
from typing import Any

import httpx2
import pytest
from openai import AsyncOpenAI

from tube.clients.llm import (
    ExtractionConfig,
    ExtractionFailedError,
    InsightDraft,
    LlmReply,
    LlmUnavailableError,
    OpenaiClient,
    VideoText,
)
from tube.enums import Provider

video_text = VideoText(title="Title", creator_name="Creator", published_on=date(2026, 11, 28), transcript="Some words")


def build_answer(content: str | None, finish_reason: str = "stop", refusal: str | None = None) -> httpx2.Response:
    message = {"role": "assistant", "content": content, "refusal": refusal}
    return httpx2.Response(
        200,
        json={
            "id": "1",
            "object": "chat.completion",
            "created": 1,
            "model": "model-served",
            "choices": [{"index": 0, "message": message, "finish_reason": finish_reason}],
        },
    )


def read_video(
    extraction_config: ExtractionConfig, response: httpx2.Response, requests: list[dict[str, Any]] | None = None
) -> LlmReply:
    def answer(request: httpx2.Request) -> httpx2.Response:
        if requests is not None:
            requests.append(json.loads(request.content))
        return response

    async def run() -> LlmReply:
        async with httpx2.AsyncClient(transport=httpx2.MockTransport(answer)) as http_client:
            openai = AsyncOpenAI(api_key="test", base_url="http://test/v1", http_client=http_client, max_retries=0)
            return await OpenaiClient(openai, extraction_config).read_video(video_text)

    return asyncio.run(run())


@pytest.mark.parametrize(
    ("provider", "limits"),
    [
        (Provider.OPENAI, {"reasoning_effort": "low", "max_completion_tokens": 1000}),
        (Provider.GEMINI, {"reasoning_effort": "low", "max_tokens": 1000}),
        (Provider.LOCAL, {"reasoning_effort": "low", "max_tokens": 1000}),
        (
            Provider.OPENROUTER,
            {"reasoning": {"effort": "low"}, "max_tokens": 1000, "provider": {"require_parameters": True}},
        ),
    ],
)
def test_request_and_answer(
    extraction_config: ExtractionConfig, insight_draft: InsightDraft, provider: Provider, limits: dict[str, Any]
) -> None:
    requests: list[dict[str, Any]] = []
    extraction_config = extraction_config.model_copy(update={"provider": provider})
    llm_reply = read_video(extraction_config, build_answer(insight_draft.model_dump_json()), requests)

    assert llm_reply == LlmReply(insight_draft=insight_draft, model_returned="model-served")
    request = requests[0]
    assert request.pop("model") == "model-test"
    assert [message["role"] for message in request["messages"]] == ["system", "user"]
    assert "Some words" in request.pop("messages")[1]["content"]
    assert request.pop("response_format")["json_schema"]["strict"] is True
    assert request.pop("stream") is False
    assert request == limits


def test_evidence_is_asked_for_before_the_verdict(
    extraction_config: ExtractionConfig, insight_draft: InsightDraft
) -> None:
    requests: list[dict[str, Any]] = []
    read_video(extraction_config, build_answer(insight_draft.model_dump_json()), requests)

    company = requests[0]["response_format"]["json_schema"]["schema"]["$defs"]["CompanyDraft"]
    fields = list(company["properties"])
    assert fields.index("quotes") < fields.index("summary") < fields.index("stance")
    assert company["required"] == fields


@pytest.mark.parametrize(
    "response",
    [
        build_answer(None, refusal="No."),
        build_answer('{"companies": [', "length"),
        build_answer("", "content_filter"),
        build_answer('{"companies": []}'),
        build_answer("Sure! Here is the summary"),
    ],
    ids=["refused", "cut off", "filtered", "fields missing", "not JSON"],
)
def test_unusable_answer(extraction_config: ExtractionConfig, response: httpx2.Response) -> None:
    with pytest.raises(ExtractionFailedError):
        read_video(extraction_config, response)


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        (401, LlmUnavailableError),
        (402, LlmUnavailableError),
        (404, LlmUnavailableError),
        (429, LlmUnavailableError),
        (503, LlmUnavailableError),
        (400, ExtractionFailedError),
        (422, ExtractionFailedError),
    ],
)
def test_errors(extraction_config: ExtractionConfig, status: int, expected: type[Exception]) -> None:
    with pytest.raises(expected):
        read_video(extraction_config, httpx2.Response(status, json={"error": {"message": "no"}}))
