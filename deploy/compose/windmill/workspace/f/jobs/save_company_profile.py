"""Fetches the chosen listing's profile from Yahoo Finance and saves it in Tube, or that no listing matched."""

import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

import yfinance

SOURCE = "yahoo_finance"


def main(company: dict[str, Any], checker_step: dict[str, Any] | None = None) -> dict[str, Any]:
    """Save the company's profile in Tube.

    :param company: as f/jobs/companies_to_check gives it, with `symbol` when the name left no doubt.
    :param checker_step: the checker's result when the model had to pick: its answer, or the error Windmill put
        in its place; None when it did not run.
    :returns: what was saved, or that the company was left waiting.
    """
    if company["needs_choice"]:
        if checker_step is None or "error" in checker_step:
            # the model server was down or the answer unusable: try again at the next run, record nothing
            return {"saved": None, "key": company["key"], "why": "the checker gave no answer"}
        symbol = checker_step["symbol"]
    else:
        symbol = company["symbol"]
    profile = fetch(symbol) if symbol else not_found()
    request = urllib.request.Request(
        f"http://tube:8000/api/companies/{urllib.parse.quote(company['key'], safe='')}/profile",
        method="PUT",
        data=json.dumps(profile).encode(),
        headers={"Content-Type": "application/json"},
    )
    try:
        urllib.request.urlopen(request, timeout=30).close()
    except urllib.error.HTTPError as error:
        raise RuntimeError(f"Tube answered {error.code}: {error.read().decode()}") from error
    return {"saved": profile["status"], "key": company["key"], "symbol": symbol, "name": profile["name"]}


def fetch(symbol: str) -> dict[str, Any]:
    """Fetch a listing's profile.

    :param symbol: the listing's symbol on Yahoo Finance.
    :returns: the profile in Tube's form.
    """
    info = yfinance.Ticker(symbol).info
    return {
        "status": "found",
        "symbol": symbol,
        "name": info.get("longName") or info.get("shortName"),
        "exchange": info.get("fullExchangeName") or info.get("exchange"),
        "sector": info.get("sector"),
        "industry": info.get("industry"),
        "description": info.get("longBusinessSummary"),
        "currency": info.get("currency"),
        "market_cap": info.get("marketCap"),
        "beta": info.get("beta"),
        "trailing_pe": info.get("trailingPE"),
        "source": SOURCE,
    }


def not_found() -> dict[str, Any]:
    """Say that no listing matched the company.

    :returns: the profile in Tube's form, empty but for its status.
    """
    empty = dict.fromkeys(["symbol", "name", "exchange", "sector", "industry", "description", "currency"])
    return {"status": "not_found", **empty, "market_cap": None, "beta": None, "trailing_pe": None, "source": SOURCE}
