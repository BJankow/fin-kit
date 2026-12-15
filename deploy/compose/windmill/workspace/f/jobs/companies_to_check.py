"""Finds the stock listings that may be each company Tube is waiting on, and picks one where the name leaves no doubt."""

import json
import re
import unicodedata
import urllib.request
from typing import Any

import yfinance

# words that say what kind of company it is, not which one: "Synektik" and "Synektik Spółka Akcyjna" are the same
LEGAL_WORDS = {
    "a", "ab", "ag", "akcyjna", "asa", "co", "company", "corp", "corporation", "group", "holding", "holdings",
    "inc", "incorporated", "limited", "ltd", "nv", "o", "oo", "oyj", "plc", "s", "sa", "se", "sp", "spa", "spolka",
    "the", "z",
}  # fmt: skip
LISTED_TYPES = {"EQUITY", "ETF"}


def main(limit: int = 20) -> dict[str, Any]:
    """Take the companies waiting for a profile from Tube and search Yahoo Finance for each.

    :param limit: how many companies at most.
    :returns: `companies`, each with its `candidates`, the `symbol` picked when the name leaves no doubt, and
        `needs_choice` when the model has to pick among the candidates.
    """
    with urllib.request.urlopen(f"http://tube:8000/api/companies/profiles/waiting?limit={limit}", timeout=30) as response:
        waiting = json.load(response)
    return {"companies": [check(company) for company in waiting]}


def check(company: dict[str, Any]) -> dict[str, Any]:
    """Find a company's possible listings and pick one when only one company matches its name.

    :param company: key, name, ticker and summary, as Tube gives them.
    :returns: the company with `candidates`, `symbol` (None when not picked) and `needs_choice`.
    """
    candidates = search(company["name"], company["ticker"])
    matching = [candidate for candidate in candidates if same_company(company["name"], candidate["name"])]
    # one company often has several listings (Warsaw, Frankfurt): they count as one
    matching_companies = {" ".join(words(candidate["name"])) for candidate in matching}
    symbol = None
    if len(matching_companies) == 1:
        guessed = [candidate for candidate in matching if candidate["symbol"].upper() == (company["ticker"] or "").upper()]
        # Yahoo lists a company's home listing first
        symbol = (guessed or matching)[0]["symbol"]
    return {
        **company,
        "candidates": candidates,
        "symbol": symbol,
        # nothing found at all means no listing: no model needed to say so
        "needs_choice": symbol is None and bool(candidates),
    }


def search(name: str, ticker: str | None) -> list[dict[str, str]]:
    """Search Yahoo Finance by name and by the guessed ticker.

    :param name: the company's name, as the creator said it.
    :param ticker: the reader's guess, or None.
    :returns: listed shares and funds, in Yahoo's order, each once.
    """
    found: dict[str, dict[str, str]] = {}
    for query in [name, ticker] if ticker else [name]:
        for quote in yfinance.Search(query, max_results=8, news_count=0).quotes:
            if quote.get("quoteType") in LISTED_TYPES and quote["symbol"] not in found:
                found[quote["symbol"]] = {
                    "symbol": quote["symbol"],
                    "name": quote.get("longname") or quote.get("shortname") or "",
                    "exchange": quote.get("exchDisp") or quote.get("exchange") or "",
                }
    return list(found.values())


def same_company(said: str, listed: str) -> bool:
    """Say whether a listing's name is the company the creator named.

    :param said: the name as the creator said it.
    :param listed: the listing's registered name.
    :returns: True when the listing's name starts with every word of the said one, legal words left out.
    """
    said_words, listed_words = words(said), words(listed)
    return bool(said_words) and listed_words[: len(said_words)] == said_words


def words(name: str) -> list[str]:
    """Split a name into plain lower-case words without accents or legal words.

    :param name: a company name.
    :returns: the words.
    """
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().casefold()
    return [word for word in re.findall(r"[a-z0-9]+", plain) if word not in LEGAL_WORDS]
