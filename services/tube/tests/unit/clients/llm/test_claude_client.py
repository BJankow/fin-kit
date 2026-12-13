import asyncio
import json
from datetime import date
from typing import Any

import httpx2
import pytest
from anthropic import AsyncAnthropic

from tube.clients.llm import (
    ClaudeClient,
    ExtractionConfig,
    ExtractionFailedError,
    InsightDraft,
    LlmReply,
    LlmUnavailableError,
    VideoText,
)

video_text = VideoText(title="Title", creator_name="Creator", published_on=date(2026, 11, 28), transcript="Some words")


def stream_answer(text: str, stop_reason: str = "end_turn") -> bytes:
    events: list[dict[str, Any]] = [
        {
            "type": "message_start",
            "message": {
                "id": "msg_1",
                "type": "message",
                "role": "assistant",
                "model": "claude-served",
                "content": [],
                "stop_reason": None,
                "stop_sequence": None,
                "usage": {"input_tokens": 1, "output_tokens": 1},
            },
        },
        {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}},
        {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": text}},
        {"type": "content_block_stop", "index": 0},
        {
            "type": "message_delta",
            "delta": {"stop_reason": stop_reason, "stop_sequence": None},
            "usage": {"output_tokens": 2},
        },
        {"type": "message_stop"},
    ]
    return "".join(f"event: {event['type']}\ndata: {json.dumps(event)}\n\n" for event in events).encode()


def read_video(
    extraction_config: ExtractionConfig, response: httpx2.Response, requests: list[dict[str, Any]] | None = None
) -> LlmReply:
    def answer(request: httpx2.Request) -> httpx2.Response:
        if requests is not None:
            requests.append(json.loads(request.content))
        return response

    async def run() -> LlmReply:
        async with httpx2.AsyncClient(transport=httpx2.MockTransport(answer)) as http_client:
            anthropic = AsyncAnthropic(api_key="test", http_client=http_client, max_retries=0)
            return await ClaudeClient(anthropic, extraction_config).read_video(video_text)

    return asyncio.run(run())


def ok(content: bytes) -> httpx2.Response:
    return httpx2.Response(200, headers={"content-type": "text/event-stream"}, content=content)


def test_request_and_answer(extraction_config: ExtractionConfig, insight_draft: InsightDraft) -> None:
    requests: list[dict[str, Any]] = []
    llm_reply = read_video(extraction_config, ok(stream_answer(insight_draft.model_dump_json())), requests)

    assert llm_reply == LlmReply(insight_draft=insight_draft, model_returned="claude-served")
    assert requests[0]["model"] == extraction_config.model
    assert "Some words" in requests[0]["messages"][0]["content"]


def test_evidence_is_asked_for_before_the_verdict(
    extraction_config: ExtractionConfig, insight_draft: InsightDraft
) -> None:
    requests: list[dict[str, Any]] = []
    read_video(extraction_config, ok(stream_answer(insight_draft.model_dump_json())), requests)

    company = requests[0]["output_config"]["format"]["schema"]["$defs"]["CompanyDraft"]
    fields = list(company["properties"])
    assert fields.index("quotes") < fields.index("summary") < fields.index("stance")
    assert company["required"] == fields


@pytest.mark.parametrize(
    "content",
    [stream_answer("", "refusal"), stream_answer('{"companies": [', "max_tokens"), stream_answer('{"companies": []}')],
    ids=["refused", "cut off", "fields missing"],
)
def test_unusable_answer(extraction_config: ExtractionConfig, content: bytes) -> None:
    with pytest.raises(ExtractionFailedError):
        read_video(extraction_config, ok(content))


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        (401, LlmUnavailableError),
        (402, LlmUnavailableError),
        (404, LlmUnavailableError),
        (429, LlmUnavailableError),
        (529, LlmUnavailableError),
        (400, ExtractionFailedError),
        (413, ExtractionFailedError),
    ],
)
def test_errors(extraction_config: ExtractionConfig, status: int, expected: type[Exception]) -> None:
    body = {"type": "error", "error": {"type": "some_error", "message": "no"}}
    with pytest.raises(expected):
        read_video(extraction_config, httpx2.Response(status, json=body))
