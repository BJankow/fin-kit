from pydantic import BaseModel, Field

from tube.repositories.extractions import CompanyRecord, UnconfirmedCompany


class CompanyList(BaseModel):
    """The companies a stock listing confirmed, and how many others were left out."""

    companies: list[CompanyRecord] = Field(..., description="Confirmed companies, filtered and sorted as asked.")
    unconfirmed: list[UnconfirmedCompany] = Field(
        ..., description="Companies mentioned in the same period that no listing confirmed, or none checked yet."
    )
