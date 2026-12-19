from fastapi import APIRouter, Query, status

from tube.repositories.company_profiles import CompanyProfile, CompanyToProfile, ConfirmedSpelling
from tube.services.company_profiles import CompanyProfileService


def build_router(company_profile_service: CompanyProfileService) -> APIRouter:
    """Build the routes that keep what stock market data says about each company spelling.

    :param company_profile_service: keeps the profiles.
    :returns: the router.
    """
    router = APIRouter(prefix="/profiles", tags=["profiles"])

    @router.get("/waiting")
    async def list_waiting_profiles(
        limit: int = Query(20, ge=1, le=200, description="How many companies at most."),
    ) -> list[CompanyToProfile]:
        """List companies with no stock market profile, or one older than a month, for a fetcher to look up.

        \f
        :param limit: how many at most.
        :returns: the companies, the most mentioned first.
        """
        return await company_profile_service.list_waiting(limit)

    @router.get("/confirmed")
    async def list_confirmed() -> list[ConfirmedSpelling]:
        """List every spelling a stock listing confirmed, so a checker can reuse it for the same name spelled apart.

        \f
        :returns: the spellings with their listing's ticker.
        """
        return await company_profile_service.list_confirmed()

    # :path, as a key is a name and may hold a slash ("60/40"), which the server decodes before routing
    @router.put("/{company_key:path}", status_code=status.HTTP_204_NO_CONTENT)
    async def save_profile(company_key: str, company_profile: CompanyProfile) -> None:
        """Store what stock market data says about a company, or that no listing matched it.

        \f
        :param company_key: key of the company, as the waiting list gives it.
        :param company_profile: the data, with its source.
        """
        await company_profile_service.save(company_key, company_profile)

    return router
