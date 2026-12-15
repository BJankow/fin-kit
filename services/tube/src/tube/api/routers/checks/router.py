from typing import Annotated, Literal

from fastapi import APIRouter, Header

from tube.services.channels import ChannelWatcher, CheckReport, CheckRunningError

from .exceptions import CheckRunningHttp


def build_router(channel_watcher: ChannelWatcher) -> APIRouter:
    """Build the route that checks the followed channels.

    :param channel_watcher: runs the check.
    :returns: the router.
    """
    router = APIRouter(prefix="/checks", tags=["checks"])

    @router.post("")
    async def check_channels(
        x_tube_action: Annotated[
            Literal["check"],
            Header(description="Must be sent. A page from another site cannot, so it cannot set off checks."),
        ],
    ) -> CheckReport:
        """Check every followed channel once and download the new captions. Answers when done, which can take long.

        \f
        :param x_tube_action: proof that the request does not come from another site.
        :returns: what the check did.
        """
        try:
            return await channel_watcher.check_once()
        except CheckRunningError as error:
            raise CheckRunningHttp from error

    return router
