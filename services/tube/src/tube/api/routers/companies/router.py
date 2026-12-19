from fastapi import APIRouter, Query, status

from tube.repositories.company_profiles import CompanyProfile, CompanyToProfile
from tube.repositories.extractions import MentionRecord
from tube.services.company_profiles import CompanyProfileService
from tube.services.videos import VideoService


def build_router(video_service: VideoService, company_profile_service: CompanyProfileService) -> APIRouter:
    """Build the routes about companies.

    :param video_service: answers what was said about them.
    :param company_profile_service: keeps what stock market data says about them.
    :returns: the router.
    """
    router = APIRouter(prefix="/companies", tags=["companies"])

    @router.get("/profiles/waiting")
    async def list_waiting_profiles(
        limit: int = Query(20, ge=1, le=200, description="How many companies at most."),
    ) -> list[CompanyToProfile]:
        """List companies with no stock market profile, or one older than a month, for a fetcher to look up.

        \f
        :param limit: how many at most.
        :returns: the companies, the most mentioned first.
        """
        return await company_profile_service.list_waiting(limit)

    # :path, as a key is a name and may hold a slash ("60/40"), which the server decodes before routing
    @router.put("/{company_key:path}/profile", status_code=status.HTTP_204_NO_CONTENT)
    async def save_profile(company_key: str, company_profile: CompanyProfile) -> None:
        """Store what stock market data says about a company, or that no listing matched it.

        \f
        :param company_key: key of the company, as the waiting list gives it.
        :param company_profile: the data, with its source.
        """
        await company_profile_service.save(company_key, company_profile)

    @router.get("/{company_key:path}/mentions")
    async def list_mentions(company_key: str) -> list[MentionRecord]:
        """List everything said about a company.

        \f
        :param company_key: the listing's ticker, such as SNT.WA, or a spelling's key, its lower-case name.
        :returns: mentions, newest first; empty when there are none.
        """
        return await video_service.list_mentions(company_key)

    return router
