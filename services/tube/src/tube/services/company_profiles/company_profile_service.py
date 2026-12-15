from datetime import UTC, datetime, timedelta

from tube.repositories.company_profiles import CompanyProfile, CompanyProfileRepository, CompanyToProfile

# companies change slowly; a month keeps sector and market value close without asking every hour
_PROFILE_LIFETIME = timedelta(days=30)


class CompanyProfileService:
    """Keeps what stock market data says about the companies the videos mention."""

    def __init__(self, company_profile_repository: CompanyProfileRepository) -> None:
        """Create the service.

        :param company_profile_repository: holds the profiles.
        """
        self._company_profile_repository = company_profile_repository

    async def list_waiting(self, limit: int) -> list[CompanyToProfile]:
        """List companies with no profile, or one older than a month.

        :param limit: how many at most.
        :returns: the companies, the most mentioned first.
        """
        return await self._company_profile_repository.list_waiting(datetime.now(UTC) - _PROFILE_LIFETIME, limit)

    async def save(self, company_key: str, company_profile: CompanyProfile) -> None:
        """Store a company's profile, replacing the one before.

        :param company_key: key of the company in mentions.
        :param company_profile: what the stock data says.
        """
        await self._company_profile_repository.save(company_key, company_profile)
