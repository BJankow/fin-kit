from typing import Any

from openai import (
    APIConnectionError,
    APIStatusError,
    AsyncOpenAI,
    BadRequestError,
    ContentFilterFinishReasonError,
    LengthFinishReasonError,
    UnprocessableEntityError,
)
from pydantic import ValidationError

from tube.enums import Provider

from .exceptions import ExtractionFailedError, LlmUnavailableError
from .extraction_config import ExtractionConfig
from .schemas import InsightDraft, LlmReply, VideoText


class OpenaiClient:
    """Reads videos with any provider that speaks OpenAI's format: OpenAI, OpenRouter, Gemini, a local server."""

    def __init__(self, openai: AsyncOpenAI, extraction_config: ExtractionConfig) -> None:
        """Create the client.

        :param openai: the SDK's client, with the provider's address.
        :param extraction_config: provider, model, settings and instructions.
        """
        self._openai = openai
        self._extraction_config = extraction_config

    async def read_video(self, video_text: VideoText) -> LlmReply:
        """Read one video. See LlmClient.

        :param video_text: the transcript and what is known about the video.
        :returns: the answer, with quotes not checked yet.
        :raises LlmUnavailableError: when the provider could not be asked.
        :raises ExtractionFailedError: when it gave no usable answer for this video.
        """
        try:
            completion = await self._openai.chat.completions.parse(
                model=self._extraction_config.model,
                response_format=InsightDraft,
                messages=[
                    {"role": "system", "content": self._extraction_config.instructions},
                    {"role": "user", "content": video_text.to_message()},
                ],
                extra_body=self._build_limits(),
            )
        except (BadRequestError, UnprocessableEntityError) as error:
            # about this request, so it must not hold up the other videos
            raise ExtractionFailedError(str(error)) from error
        except (APIStatusError, APIConnectionError) as error:
            raise LlmUnavailableError(str(error)) from error
        except LengthFinishReasonError as error:
            raise ExtractionFailedError("the model stopped early: max_tokens reached") from error
        except ContentFilterFinishReasonError as error:
            raise ExtractionFailedError("the model stopped early: content filter") from error
        except ValidationError as error:
            raise ExtractionFailedError(f"the answer does not fit the JSON fields: {error}") from error
        message = completion.choices[0].message
        if message.parsed is None:
            raise ExtractionFailedError(
                f"the model gave no answer: {message.refusal or completion.choices[0].finish_reason}"
            )
        return LlmReply(insight_draft=message.parsed, model_returned=completion.model)

    async def close(self) -> None:
        """Close the connection."""
        await self._openai.close()

    def _build_limits(self) -> dict[str, Any]:
        effort, max_tokens = self._extraction_config.effort, self._extraction_config.max_tokens
        match self._extraction_config.provider:
            case Provider.OPENAI:
                # its thinking models refuse max_tokens
                return {"reasoning_effort": effort, "max_completion_tokens": max_tokens}
            case Provider.OPENROUTER:
                return {
                    "reasoning": {"effort": effort},
                    "max_tokens": max_tokens,
                    # otherwise it may pick a host that ignores the JSON fields
                    "provider": {"require_parameters": True},
                }
            case _:
                return {"reasoning_effort": effort, "max_tokens": max_tokens}
