from typing import Annotated, Literal

from fastapi import APIRouter, Header, Query

from tube.clients.llm import ExtractionFailedError, LlmUnavailableError
from tube.services.videos import TranscriptMissingError, VideoInsight, VideoNotFoundError, VideoService

from .exceptions import ReadingFailedHttp, TranscriptMissingHttp, VideoNotFoundHttp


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
