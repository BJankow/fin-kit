from fastapi import APIRouter

from tube.services.processing import ProcessingService, ProcessingStatus


def build_router(processing_service: ProcessingService) -> APIRouter:
    """Build the route about the processing step.

    :param processing_service: answers it.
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

    return router
