from typing import Annotated, Literal

from fastapi import APIRouter, Header, status

from tube.clients.windmill import WindmillUnavailableError
from tube.services.processing import (
    NothingWaitingError,
    ProcessingRun,
    ProcessingRunningError,
    ProcessingService,
    ProcessingStatus,
)

from .exceptions import NothingWaitingHttp, ProcessingRunningHttp, WindmillUnavailableHttp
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
        """Have Windmill process waiting videos now, newest first, those on hold included, with the hourly run's model.

        Answers once the run is queued; the Channels tab shows the queue shrink.

        \f
        :param processing_start: how many.
        :param x_tube_action: proof that the request does not come from another site.
        :returns: the run.
        """
        try:
            return await processing_service.start(processing_start.limit)
        except NothingWaitingError as error:
            raise NothingWaitingHttp from error
        except ProcessingRunningError as error:
            raise ProcessingRunningHttp from error
        except WindmillUnavailableError as error:
            raise WindmillUnavailableHttp from error

    return router
