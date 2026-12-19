from datetime import UTC, datetime, timedelta

from tube.repositories.company_profiles import (
    CompanyProfile,
    CompanyProfileRepository,
    CompanyToProfile,
    ConfirmedSpelling,
)

# companies change slowly; a month keeps sector and market value close without asking every hour
_PROFILE_LIFETIME = timedelta(days=30)
# a miss is more often a misheard name a later reading spells right, so it is tried again sooner
_NOT_FOUND_LIFETIME = timedelta(days=7)


class CompanyProfileService:
    """Keeps what stock market data says about the companies the videos mention."""

    def __init__(self, company_profile_repository: CompanyProfileRepository) -> None:
        """Create the service.

        :param company_profile_repository: holds the profiles.
        """
        self._company_profile_repository = company_profile_repository

    async def list_waiting(self, limit: int) -> list[CompanyToProfile]:
        """List companies with no profile, one older than a month, or no listing found for a week.

        :param limit: how many at most.
        :returns: the companies, the most mentioned first.
        """
        now = datetime.now(UTC)
        return await self._company_profile_repository.list_waiting(
            found_before=now - _PROFILE_LIFETIME, not_found_before=now - _NOT_FOUND_LIFETIME, limit=limit
        )

    async def list_confirmed(self) -> list[ConfirmedSpelling]:
        """List every spelling a stock listing confirmed, for a checker to reuse on another spelling.

        :returns: the spellings with their listing's ticker.
        """
        return await self._company_profile_repository.list_confirmed()

    async def save(self, company_key: str, company_profile: CompanyProfile) -> None:
        """Store a company's profile, replacing the one before.

        :param company_key: key of the company in mentions.
        :param company_profile: what the stock data says.
        """
        await self._company_profile_repository.save(company_key, company_profile)
