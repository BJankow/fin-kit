"""Finds the stock listings that may be each company Tube is waiting on, and picks one where the name leaves no doubt."""

import difflib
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
# Germany's regional exchanges list many foreign shares as well: their listing is rarely the company's home
SECONDARY_EXCHANGES = {"Berlin", "Dusseldorf Stock Exchange", "Frankfurt", "Hamburg", "Hanover", "Munich", "Stuttgart"}
# "Synectik" heard for Synektik scores 0.88; unrelated short names stay well below
SIMILAR_ENOUGH = 0.85
SHORTEST_PREFIX = 4


def main(limit: int = 20) -> dict[str, Any]:
    """Take the companies waiting for a profile from Tube and search Yahoo Finance for each.

    :param limit: how many companies at most.
    :returns: `companies`, each with its `candidates`, the `symbol` picked when the name leaves no doubt, and
        `needs_choice` when the model has to pick among the candidates or confirm the pick.
    """
    with urllib.request.urlopen(f"http://tube:8000/api/companies/profiles/waiting?limit={limit}", timeout=30) as response:
        waiting = json.load(response)
    return {"companies": [check(company) for company in waiting]}


def check(company: dict[str, Any]) -> dict[str, Any]:
    """Find a company's possible listings and pick one when only one company matches its name.

    :param company: key, name, ticker, summary and the listing confirmed before, as Tube gives them.
    :returns: the company with `candidates`, `symbol` (None when not picked) and `needs_choice`.
    """
    if company["symbol"]:
        # a refresh: the listing was confirmed before, only its numbers are fetched again
        return {**company, "candidates": [], "needs_choice": False}
    candidates = search(company["name"], company["ticker"])
    matching = [candidate for candidate in candidates if same_company(company["name"], candidate["name"])]
    # a misheard name finds nothing whole; its beginning often still finds the company
    for prefix in prefixes(company["name"]):
        if matching:
            break
        candidates = merge(candidates, search_once(prefix))
        matching = [candidate for candidate in candidates if same_company(company["name"], candidate["name"])]
    # one company often has several listings (Warsaw, Frankfurt): they count as one
    matching_companies = {" ".join(words(candidate["name"])) for candidate in matching}
    symbol = None
    if len(matching_companies) == 1:
        listing = home_listing(matching, company["ticker"])
        if listing["exchange"] in SECONDARY_EXCHANGES:
            # only listings abroad found: the names the stock data itself uses usually find the home one, each
            # listing's in turn: "Cyber Folks SA" (Dusseldorf) finds only itself, "cyber_Folks S.A." (Frankfurt) Warsaw
            for listed_name in dict.fromkeys(candidate["name"] for candidate in matching):
                candidates = merge(candidates, search_once(listed_name))
            matching = [candidate for candidate in candidates if words(candidate["name"]) == words(listing["name"])]
            listing = home_listing(matching, company["ticker"])
        # still only abroad: no pick, so the checker searches on for the home listing instead of settling
        symbol = None if listing["exchange"] in SECONDARY_EXCHANGES else listing["symbol"]
    return {
        **company,
        "candidates": candidates,
        "symbol": symbol,
        # even with nothing found the checker gets a turn: a misheard name finds nothing until respelled.
        # A name match the reader's ticker does not back may be a namesake ("Synectis" found Synectics plc,
        # not Synektik): the checker then compares what the video says the company does with the listing's
        "needs_choice": symbol is None or not ticker_agrees(symbol, company["ticker"]),
    }


def ticker_agrees(symbol: str, ticker: str | None) -> bool:
    """Say whether the reader's ticker guess backs a listing found by name.

    :param symbol: the listing's symbol on Yahoo Finance, such as XTB.WA.
    :param ticker: the reader's guess, or None.
    :returns: True when both are the same before any exchange suffix.
    """
    return bool(ticker) and symbol.upper().split(".")[0] == (ticker or "").upper().split(".")[0]


def home_listing(listings: list[dict[str, str]], ticker: str | None) -> dict[str, str]:
    """Pick a company's home listing among its listings.

    :param listings: listings of one company, in Yahoo's order.
    :param ticker: the reader's guess, or None.
    :returns: the guessed listing when it is one of them, else the first not on a German regional exchange,
        else the first.
    """
    guessed = [listing for listing in listings if listing["symbol"].upper() == (ticker or "").upper()]
    primary = [listing for listing in listings if listing["exchange"] not in SECONDARY_EXCHANGES]
    return (guessed or primary or listings)[0]


def search(name: str, ticker: str | None) -> list[dict[str, str]]:
    """Search Yahoo Finance by name, by its other spellings and by the guessed ticker.

    :param name: the company's name, as the creator said it.
    :param ticker: the reader's guess, or None.
    :returns: listed shares and funds, in Yahoo's order, each once.
    """
    # Yahoo finds "cyber_Folks" but not "Cyber Folks" or "Cyber-Folks": a company's own spelling may join its words
    spaced = re.sub(r"[\s-]+", " ", name)
    queries = [name, spaced.replace(" ", "_"), spaced.replace(" ", ""), ticker]
    return merge(*(search_once(query) for query in dict.fromkeys(query for query in queries if query)))


def prefixes(name: str) -> list[str]:
    """Give ever shorter beginnings of a name's first word, to search by.

    :param name: the company's name, as the creator said it.
    :returns: the beginnings, longest first, none shorter than SHORTEST_PREFIX.
    """
    first = (name.split() or [""])[0]
    return [first[:length] for length in range(len(first) - 1, SHORTEST_PREFIX - 1, -1)]


def search_once(query: str) -> list[dict[str, str]]:
    """Search Yahoo Finance once.

    :param query: what to search for.
    :returns: listed shares and funds, in Yahoo's order.
    """
    return [
        {
            "symbol": quote["symbol"],
            "name": quote.get("longname") or quote.get("shortname") or "",
            "exchange": quote.get("exchDisp") or quote.get("exchange") or "",
        }
        for quote in yfinance.Search(query, max_results=8, news_count=0).quotes
        if quote.get("quoteType") in LISTED_TYPES
    ]


def merge(*found: list[dict[str, str]]) -> list[dict[str, str]]:
    """Join search results, keeping each listing once, in the order first found.

    :param found: results of several searches.
    :returns: the listings.
    """
    listings: dict[str, dict[str, str]] = {}
    for results in found:
        for listing in results:
            listings.setdefault(listing["symbol"], listing)
    return list(listings.values())


def same_company(said: str, listed: str) -> bool:
    """Say whether a listing's name is the company the creator named.

    :param said: the name as the creator said it.
    :param listed: the listing's registered name.
    :returns: True when the listing's name starts with the said one's words, each spelled nearly the same, legal
        words left out.
    """
    said_words, listed_words = words(said), words(listed)
    return (
        bool(said_words)
        and len(listed_words) >= len(said_words)
        and all(
            difflib.SequenceMatcher(None, said_word, listed_word).ratio() >= SIMILAR_ENOUGH
            for said_word, listed_word in zip(said_words, listed_words, strict=False)
        )
    )


def words(name: str) -> list[str]:
    """Split a name into plain lower-case words without accents or legal words.

    :param name: a company name.
    :returns: the words.
    """
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().casefold()
    # single letters are left out too: a share class, or the stray "I" some listings end with
    return [word for word in re.findall(r"[a-z0-9]+", plain) if word not in LEGAL_WORDS and len(word) > 1]
