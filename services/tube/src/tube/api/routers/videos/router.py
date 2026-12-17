from typing import Annotated, Any

from fastapi import APIRouter, Query, status

from tube.enums import WaitingScope
from tube.services.extractions import CheckedInsight, WaitingCount, build_extraction_schema
from tube.services.videos import TranscriptMissingError, VideoInsight, VideoNotFoundError, VideoService, VideoTranscript

from .exceptions import TranscriptMissingHttp, VideoNotFoundHttp
from .schemas import NewExtraction, NewFailure, VideoClaim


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
        scope: Annotated[
            WaitingScope,
            Query(
                description="`new`: only videos published in the last week, as processed on schedule. `all`: also older ones on hold. `outdated`: instead, videos processed with an older form, to read again."
            ),
        ] = WaitingScope.ALL,
    ) -> list[VideoTranscript]:
        """List videos of followed channels that have a transcript and were never processed, or, for `outdated`, were processed with an older form.

        \f
        :param fingerprint: version of the reader.
        :param scope: only the new ones, those on hold too, or those whose result is outdated.
        :returns: videos, newest first.
        """
        return await video_service.list_waiting(fingerprint, scope)

    @router.get("/waiting/count")
    async def count_waiting() -> WaitingCount:
        """Count the videos waiting to be processed: new ones and those on hold. Those a reader gave up on are left out.

        \f
        :returns: the counts.
        """
        return await video_service.count_waiting()

    @router.post("/claims")
    async def claim(video_claim: VideoClaim) -> VideoTranscript | None:
        """Hand a job the next video to read, newest first, or the one it names, and hold it for that job.

        No other job gets it until the job saves its reading or failure, or 30 minutes pass. Two jobs asking
        at once get different videos. Null when no free video waits.

        \f
        :param video_claim: the job, the reader's version and which videos.
        :returns: the video with its transcript as text, or None.
        """
        return await video_service.claim(
            video_claim.job_id, video_claim.fingerprint, video_claim.scope, video_claim.video_id
        )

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
                video_id,
                new_extraction.reader,
                new_extraction.model_returned,
                new_extraction.insight_draft,
                new_extraction.duration_ms,
                new_extraction.job_id,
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
            await video_service.save_failure(video_id, new_failure.reader, new_failure.error, new_failure.job_id)
        except VideoNotFoundError as error:
            raise VideoNotFoundHttp from error

    return router
