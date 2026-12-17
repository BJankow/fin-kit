from typing import Annotated, Literal

from fastapi import APIRouter, Header, status

from tube.clients.windmill import WindmillUnavailableError
from tube.services.processing import (
    NothingWaitingError,
    ProcessingRun,
    ProcessingService,
    ProcessingStatus,
    VideoClaimedError,
)
from tube.services.videos import TranscriptMissingError, VideoNotFoundError

from .exceptions import (
    NothingWaitingHttp,
    TranscriptMissingHttp,
    VideoClaimedHttp,
    VideoNotFoundHttp,
    WindmillUnavailableHttp,
)
from .schemas import ProcessingStart


def build_router(processing_service: ProcessingService) -> APIRouter:
    """Build the routes about the processing step.

    :param processing_service: answers them.
    :returns: the router.
    """
    router = APIRouter(prefix="/processing", tags=["processing"])

    @router.get("")
    async def get_status() -> ProcessingStatus:
        """Say what waits to be processed, what each reader did in the last 24 hours, and whether LM Studio answers.

        \f
        :returns: the status.
        """
        return await processing_service.get_status()

    @router.post("", status_code=status.HTTP_202_ACCEPTED)
    async def start(
        processing_start: ProcessingStart,
        x_tube_action: Annotated[
            Literal["process"],
            Header(description="Must be sent. A page from another site cannot, so it cannot start runs."),
        ],
    ) -> ProcessingRun:
        """Have Windmill process waiting videos now, newest first, with the hourly run's model.

        Runs may go side by side: each claims videos no other run holds, one at a time, and the graphics
        card reads one video at a time. Answers once the run is queued; the Jobs tab shows how far it got.

        \f
        :param processing_start: which and how many.
        :param x_tube_action: proof that the request does not come from another site.
        :returns: the run.
        """
        try:
            return await processing_service.start(processing_start.limit, processing_start.scope)
        except NothingWaitingError as error:
            raise NothingWaitingHttp from error
        except WindmillUnavailableError as error:
            raise WindmillUnavailableHttp from error

    @router.post("/videos/{video_id}", status_code=status.HTTP_202_ACCEPTED)
    async def start_video(
        video_id: str,
        x_tube_action: Annotated[
            Literal["process"],
            Header(description="Must be sent. A page from another site cannot, so it cannot start runs."),
        ],
    ) -> ProcessingRun:
        """Have Windmill process one video now, also one processed before, with the hourly run's model.

        The new result is shown from then on; the old one stays in the database.

        \f
        :param video_id: YouTube video ID.
        :param x_tube_action: proof that the request does not come from another site.
        :returns: the run.
        """
        try:
            return await processing_service.start_video(video_id)
        except VideoNotFoundError as error:
            raise VideoNotFoundHttp from error
        except TranscriptMissingError as error:
            raise TranscriptMissingHttp from error
        except VideoClaimedError as error:
            raise VideoClaimedHttp from error
        except WindmillUnavailableError as error:
            raise WindmillUnavailableHttp from error

    return router
