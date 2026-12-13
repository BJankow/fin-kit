from anthropic import (
    APIConnectionError,
    APIStatusError,
    AsyncAnthropic,
    BadRequestError,
    ContentTooLargeError,
    transform_schema,
)
from pydantic import ValidationError

from .exceptions import ExtractionFailedError, LlmUnavailableError
from .extraction_config import ExtractionConfig
from .schemas import InsightDraft, LlmReply, VideoText


class ClaudeClient:
    """Reads videos with Claude."""

    def __init__(self, anthropic: AsyncAnthropic, extraction_config: ExtractionConfig) -> None:
        """Create the client.

        :param anthropic: the SDK's client.
        :param extraction_config: model, settings and instructions.
        """
        self._anthropic = anthropic
        self._extraction_config = extraction_config

    async def read_video(self, video_text: VideoText) -> LlmReply:
        """Read one video. See LlmClient.

        .. note:: No fallback model is set: a refused video fails instead of being read by another model unnoticed.

        :param video_text: the transcript and what is known about the video.
        :returns: the answer, with quotes not checked yet.
        :raises LlmUnavailableError: when Claude could not be asked.
        :raises ExtractionFailedError: when it gave no usable answer for this video.
        """
        try:
            # streamed, because the SDK refuses answers this long in one piece
            async with self._anthropic.messages.stream(
                model=self._extraction_config.model,
                max_tokens=self._extraction_config.max_tokens,
                system=self._extraction_config.instructions,
                output_config={
                    "effort": self._extraction_config.effort,
                    "format": {"type": "json_schema", "schema": transform_schema(InsightDraft)},
                },
                messages=[{"role": "user", "content": self._write_message(video_text)}],
            ) as stream:
                message = await stream.get_final_message()
        except (BadRequestError, ContentTooLargeError) as error:
            # about this request, so it must not hold up the other videos
            raise ExtractionFailedError(str(error)) from error
        except (APIStatusError, APIConnectionError) as error:
            raise LlmUnavailableError(str(error)) from error
        if message.stop_reason != "end_turn":
            raise ExtractionFailedError(f"the model stopped early: {message.stop_reason}")
        text = "".join(block.text for block in message.content if block.type == "text")
        try:
            insight_draft = InsightDraft.model_validate_json(text)
        except ValidationError as error:
            raise ExtractionFailedError(f"the answer does not fit the JSON fields: {error}") from error
        return LlmReply(insight_draft=insight_draft, model_returned=message.model)

    @staticmethod
    def _write_message(video_text: VideoText) -> str:
        return (
            f"Title: {video_text.title}\n"
            f"Channel: {video_text.creator_name}\n"
            f"Published: {video_text.published_on.isoformat()}\n\n"
            f"<transcript>\n{video_text.transcript}\n</transcript>"
        )
