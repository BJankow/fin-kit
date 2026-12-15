from collections.abc import Callable

import pytest

from tube.schemas import CompanyDraft


@pytest.mark.parametrize("filler", ["N/A", "NOT_STATED", "none known", ""])
def test_a_filler_ticker_becomes_none(build_company_draft: Callable[..., CompanyDraft], filler: str) -> None:
    assert build_company_draft("Ipopema", filler, []).ticker is None


@pytest.mark.parametrize(
    ("written", "kept"),
    [
        ("pko.wa", "PKO.WA"),
        ("BRK-B", "BRK-B"),
        ("GC=F", "GC=F"),
        ("^GSPC", "^GSPC"),
        ("M&M.NS", "M&M.NS"),
        ("BAJAJ-AUTO.NS", "BAJAJ-AUTO.NS"),
    ],
)
def test_a_real_ticker_is_kept_in_upper_case(
    build_company_draft: Callable[..., CompanyDraft], written: str, kept: str
) -> None:
    assert build_company_draft("Company", written, []).ticker == kept


def test_the_reader_is_given_the_ticker_pattern() -> None:
    ticker_schema = CompanyDraft.model_json_schema()["properties"]["ticker"]
    assert {"type": "string", "pattern": r"^\^?[A-Z0-9][A-Z0-9.=&-]{0,19}$"} in ticker_schema["anyOf"]
