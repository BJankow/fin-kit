from typing import Annotated, Any, Literal

from fastapi import APIRouter, Header, Query, status

from tube.clients.llm import ExtractionFailedError, LlmUnavailableError
from tube.services.extractions import CheckedInsight
from tube.services.videos import TranscriptMissingError, VideoInsight, VideoNotFoundError, VideoService, VideoTranscript

from .exceptions import ReadingFailedHttp, TranscriptMissingHttp, VideoNotFoundHttp
from .extraction_schema import build_extraction_schema
from .schemas import NewExtraction, NewFailure


def build_router(video_service: VideoService) -> APIRouter:
    """Build the routes about videos.

    :param video_service: answers them.
    :returns: the router.
    """
    router = APIRouter(prefix="/videos", tags=["videos"])

    @router.get("")
    async def list_videos(
        limit: Annotated[int, Query(ge=1, le=200, description="How many videos at most.")] = 30,
    ) -> list[VideoInsight]:
        """List the newest videos with what was read from them.

        \f
        :param limit: how many at most.
        :returns: videos, newest first.
        """
        return await video_service.list_recent(limit)

    @router.get("/extraction-schema")
    async def get_extraction_schema() -> dict[str, Any]:
        """Give the JSON schema a reader fills in for one video, its fields in the order to write them.

        \f
        :returns: the schema that saving an extraction checks the answer against.
        """
        return build_extraction_schema()

    @router.get("/waiting")
    async def list_waiting(
        fingerprint: Annotated[
            str, Query(description="Version of the reader. Videos it failed on too often are left out.")
        ],
    ) -> list[VideoTranscript]:
        """List videos of followed channels that have a transcript and were never read.

        \f
        :param fingerprint: version of the reader.
        :returns: videos, newest first.
        """
        return await video_service.list_waiting(fingerprint)

    @router.get("/{video_id}/transcript")
    async def get_transcript(video_id: str) -> VideoTranscript:
        """Give one video with its transcript as text, also one already read, to read it again.

        \f
        :param video_id: YouTube video ID.
        :returns: the video.
        """
        try:
            return await video_service.get_transcript(video_id)
        except VideoNotFoundError as error:
            raise VideoNotFoundHttp from error
        except TranscriptMissingError as error:
            raise TranscriptMissingHttp from error

    @router.put("/{video_id}/extraction")
    async def save_extraction(video_id: str, new_extraction: NewExtraction) -> CheckedInsight:
        """Store what a reader found as the video's current result. Quotes not found in the transcript are dropped.

        \f
        :param video_id: YouTube video ID.
        :param new_extraction: the reader and its answer.
        :returns: what was stored and which quotes were rejected.
        """
        try:
            return await video_service.save_extraction(
                video_id, new_extraction.reader, new_extraction.model_returned, new_extraction.insight_draft
            )
        except VideoNotFoundError as error:
            raise VideoNotFoundHttp from error
        except TranscriptMissingError as error:
            raise TranscriptMissingHttp from error

    @router.post("/{video_id}/failures", status_code=status.HTTP_204_NO_CONTENT)
    async def save_failure(video_id: str, new_failure: NewFailure) -> None:
        """Record that a reader gave no usable answer. After a few the video stops waiting for that reader.

        \f
        :param video_id: YouTube video ID.
        :param new_failure: the reader and what went wrong.
        """
        try:
            await video_service.save_failure(video_id, new_failure.reader, new_failure.error)
        except VideoNotFoundError as error:
            raise VideoNotFoundHttp from error

    @router.post("/{video_id}/extractions")
    async def reread_video(
        video_id: str,
        x_tube_action: Annotated[
            Literal["reread"],
            Header(description="Must be sent. A page from another site cannot, so it cannot spend your credit."),
        ],
    ) -> VideoInsight:
        """Have the LLM read a video again. Takes a minute or two and costs money.

        \f
        :param video_id: YouTube video ID.
        :param x_tube_action: proof that the request does not come from another site.
        :returns: the video with its new result.
        """
        try:
            return await video_service.reread(video_id)
        except VideoNotFoundError as error:
            raise VideoNotFoundHttp from error
        except TranscriptMissingError as error:
            raise TranscriptMissingHttp from error
        except (LlmUnavailableError, ExtractionFailedError) as error:
            raise ReadingFailedHttp(str(error)) from error

    return router
