from datetime import datetime

from pydantic import Field

from .company_profile import CompanyProfile


class CompanyProfileRecord(CompanyProfile):
    """A stored company profile."""

    company_key: str = Field(..., description="Key of the company in mentions.")
    fetched_at: datetime = Field(..., description="When the data was fetched.")
