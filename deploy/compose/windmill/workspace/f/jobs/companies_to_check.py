"""Finds the stock listings that may be each company Tube is waiting on, and picks one where the name leaves no doubt.

Wikidata first: it knows other names (PKO BP, Pekao, PZU) and which listing is whose. Then Yahoo Finance by name,
then OpenFIGI for Warsaw, which lists every share there but by official name only. Yahoo's symbol is what is saved:
its prices and descriptions are what Tube shows.
"""

import difflib
import json
import re
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from typing import Any

import yfinance

# words that say what kind of company it is, not which one: "Synektik" and "Synektik Spółka Akcyjna" are the same
LEGAL_WORDS = {
    "a", "ab", "ag", "akcyjna", "asa", "co", "company", "corp", "corporation", "group", "holding", "holdings",
    "inc", "incorporated", "limited", "ltd", "nv", "o", "oo", "oyj", "plc", "s", "sa", "se", "sp", "spa", "spolka",
    "the", "z",
}  # fmt: skip
# words a model adds to a search that Yahoo then finds nothing for: "Synektik S.A. WSE" finds nothing, "Synektik" does
EXCHANGE_WORDS = {"exchange", "gielda", "gpw", "nasdaq", "nyse", "stock", "ticker", "wse"}
LISTED_TYPES = {"EQUITY", "ETF"}
FUND = "ETF"
# Germany's regional exchanges list many foreign shares as well: their listing is rarely the company's home
SECONDARY_EXCHANGES = {"Berlin", "Dusseldorf Stock Exchange", "Frankfurt", "Hamburg", "Hanover", "Munich", "Stuttgart"}
# "Synectik" heard for Synektik scores 0.88; unrelated short names stay well below
SIMILAR_ENOUGH = 0.85
SHORTEST_PREFIX = 4
# Wikimedia asks every client to name itself
USER_AGENT = "fin-kit/1.0 (self-hosted; company listing check)"
# Wikidata's stock exchanges, by item, with the suffix Yahoo gives their symbols; a listing elsewhere is left out
WIKIDATA_EXCHANGES = {
    "Q13677": "", "Q82059": "", "Q1930860": "",  # New York, Nasdaq, OTC Markets
    "Q59551": ".WA", "Q151139": ".DE", "Q171240": ".L", "Q2385849": ".PA", "Q478720": ".AS", "Q1146518": ".BR",
    "Q936563": ".MI", "Q617426": ".MC", "Q661834": ".SW", "Q909158": ".OL", "Q1019992": ".ST", "Q1019983": ".CO",
    "Q581755": ".HE", "Q1752646": ".PR", "Q217475": ".T", "Q496672": ".HK", "Q517750": ".SZ", "Q739514": ".SS",
    "Q495364": ".KS", "Q548621": ".TW", "Q732670": ".AX", "Q818723": ".TO", "Q796297": ".SA", "Q638740": ".NS",
    "Q1507974": ".TA",
}  # fmt: skip
# its statements: P414 stock exchange, with P249 ticker and P582 end time as qualifiers
STOCK_EXCHANGE, TICKER, ENDED = "P414", "P249", "P582"
TUBE_LOOKUPS = "http://tube:8000/api/lookups"


class Pacer:
    """Spaces the calls to one public service, so a run stays under its limit."""

    def __init__(self, pause_s: float) -> None:
        """Create the pacer.

        :param pause_s: seconds at least between two calls.
        """
        self._pause_s = pause_s
        self._called_at = 0.0

    def wait(self) -> None:
        """Wait until the next call may go out."""
        time.sleep(max(0.0, self._called_at + self._pause_s - time.monotonic()))
        self._called_at = time.monotonic()


# Wikidata turned bursts away with 429; OpenFIGI without a key answers about 5 searches a minute
WIKIDATA_PACER = Pacer(1.0)
OPENFIGI_PACER = Pacer(13.0)
# answers already had in this run: spellings of one company ask the same questions
_answers: dict[tuple[str, str], Any] = {}


def main(limit: int = 20) -> dict[str, Any]:
    """Take the companies waiting for a profile from Tube and search Yahoo Finance for each.

    :param limit: how many companies at most.
    :returns: `companies`, each with its `candidates`, the `symbol` picked when the name leaves no doubt, and
        `needs_choice` when the model has to pick among the candidates or confirm the pick.
    """
    with urllib.request.urlopen(f"http://tube:8000/api/profiles/waiting?limit={limit}", timeout=30) as response:
        waiting = json.load(response)
    with urllib.request.urlopen("http://tube:8000/api/profiles/confirmed", timeout=30) as response:
        confirmed = json.load(response)
    symbols_by_letters: dict[str, set[str]] = {}
    for spelling in confirmed:
        symbols_by_letters.setdefault(letters(spelling["key"]), set()).add(spelling["symbol"])
    return {"companies": [check(company, symbols_by_letters) for company in waiting]}


def check(company: dict[str, Any], symbols_by_letters: dict[str, set[str]]) -> dict[str, Any]:
    """Find a company's possible listings and pick one when only one company matches its name.

    :param company: key, name, ticker, summary and the listing confirmed before, as Tube gives them.
    :param symbols_by_letters: the tickers of the spellings confirmed so far, by their letters.
    :returns: the company with `candidates`, `symbol` (None when not picked) and `needs_choice`.
    """
    if company["symbol"]:
        # a refresh: the listing was confirmed before, only its numbers are fetched again
        return {**company, "candidates": [], "needs_choice": False}
    known = wikidata_listings(company["name"])
    if known:
        # Wikidata knows the name, or another name, of one listed company: no doubt is left for a model to weigh
        listing = home_listing(known, company["ticker"])
        return {**company, "candidates": known, "symbol": listing["symbol"], "needs_choice": False, "found_by": "wikidata"}
    # "Cyberfolks" is "cyber folks", confirmed before, though no search finds it written as one word. Only the same
    # letters: legal words count here, so "ING" never takes "ING Group"'s listing. The checker still compares it
    # with what the video says, as it does a match by name
    reused = symbols_by_letters.get(letters(company["name"]), set())
    if len(reused) == 1 and (listings := verified(sorted(reused))):
        return {**company, "candidates": listings, "symbol": listings[0]["symbol"], "needs_choice": True, "found_by": "spelling"}
    candidates = search(company["name"], company["ticker"])
    matching = [candidate for candidate in candidates if same_company(company["name"], candidate)]
    if not matching:
        # Yahoo's search misses some official names: OpenFIGI lists every Warsaw share by its official name
        candidates = merge(candidates, openfigi_listings(company["name"]))
        matching = [candidate for candidate in candidates if same_company(company["name"], candidate)]
    # a misheard name finds nothing whole; its beginning often still finds the company
    for prefix in prefixes(company["name"]):
        if matching:
            break
        candidates = merge(candidates, search_once(prefix))
        matching = [candidate for candidate in candidates if same_company(company["name"], candidate)]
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
        "found_by": "yahoo",
    }


def wikidata_listings(name: str) -> list[dict[str, str]]:
    """Find the listings of the one listed company Wikidata knows by this name or another name.

    :param name: the company's name, as the reader wrote it.
    :returns: its listings that Yahoo knows, in Yahoo's form; empty when no listed company, or more than one,
        answers to the name, or Wikidata does not answer.
    """
    try:
        symbols_by_item = cached("wikidata_listings", name, lambda: ask_wikidata(name))
    except (urllib.error.URLError, KeyError, ValueError) as error:
        # Wikidata is a shortcut: without it, Yahoo and the model still decide
        print(f"Wikidata gave no answer for {name!r}: {error}")
        return []
    # "Apple" is a fruit and a company; only listed items count, and two listed ones leave the doubt open
    if len(symbols_by_item) != 1:
        return []
    return verified(next(iter(symbols_by_item.values())))


def ask_wikidata(name: str) -> dict[str, list[str]]:
    """Ask Wikidata which items answer to a name, and where each is listed; two requests in all.

    :param name: the company's name, as the reader wrote it.
    :returns: Yahoo symbols by item, for the items listed on an exchange Yahoo covers.
    """
    search = {"action": "wbsearchentities", "search": name, "language": "en", "type": "item", "limit": 7}
    hits = call_wikidata(search)["search"]
    # a whole name or other name only: "PZU" is the alias PZU, not any longer name that begins with it
    items = list(dict.fromkeys(hit["id"] for hit in hits if joined(hit["match"]["text"]) == joined(name)))
    if not items:
        return {}
    # the API, not the query service: that one slows to a request a minute whenever it is overloaded
    entities = call_wikidata({"action": "wbgetentities", "ids": "|".join(items), "props": "claims"})["entities"]
    symbols_by_item = {
        item: sorted({symbol for statement in entity.get("claims", {}).get(STOCK_EXCHANGE, []) if (symbol := current_listing(statement))})
        for item, entity in entities.items()
    }
    return {item: symbols for item, symbols in symbols_by_item.items() if symbols}


def call_wikidata(params: dict[str, Any]) -> Any:
    """Call Wikidata's API, paced, waiting once as long as it asks when it turns a call away.

    :param params: the API's parameters, without the format.
    :returns: the answer.
    """
    url = f"https://www.wikidata.org/w/api.php?{urllib.parse.urlencode({**params, 'format': 'json'})}"
    for attempt in range(2):
        WIKIDATA_PACER.wait()
        try:
            return call_json(url)
        except urllib.error.HTTPError as error:
            if error.code != 429 or attempt:
                raise
            time.sleep(min(int(error.headers.get("Retry-After") or 30), 120))
    raise AssertionError("unreachable")


def current_listing(statement: dict[str, Any]) -> str | None:
    """Read a Wikidata stock exchange statement as a Yahoo symbol.

    :param statement: one P414 statement, with its qualifiers.
    :returns: the symbol; None when the listing ended, is marked wrong, has no ticker or is on an exchange not mapped.
    """
    qualifiers = statement.get("qualifiers", {})
    if statement.get("rank") == "deprecated" or ENDED in qualifiers or TICKER not in qualifiers:
        return None
    exchange = statement["mainsnak"].get("datavalue", {}).get("value", {}).get("id")
    suffix = WIKIDATA_EXCHANGES.get(exchange or "")
    ticker = qualifiers[TICKER][0].get("datavalue", {}).get("value")
    return yahoo_symbol(ticker, suffix) if suffix is not None and ticker else None


def openfigi_listings(name: str) -> list[dict[str, str]]:
    """Find Warsaw shares by official name in OpenFIGI.

    :param name: the company's name, as the reader wrote it.
    :returns: the shares Yahoo knows, in Yahoo's form; empty when none is found or OpenFIGI does not answer.
    """
    try:
        tickers = cached("openfigi_search", bare(name), lambda: ask_openfigi(bare(name)))
    except (urllib.error.URLError, ValueError) as error:
        print(f"OpenFIGI gave no answer for {name!r}: {error}")
        return []
    return verified([f"{ticker}.WA" for ticker in tickers])


def ask_openfigi(name: str) -> list[str]:
    """Search OpenFIGI for Warsaw shares by name, paced to its limit without a key.

    :param name: the company's name, as the reader wrote it.
    :returns: the tickers of the first shares found.
    """
    OPENFIGI_PACER.wait()
    body = {"query": name, "exchCode": "PW", "securityType": "Common Stock"}
    request = urllib.request.Request(
        "https://api.openfigi.com/v3/search",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json", "User-Agent": USER_AGENT},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        found = json.load(response).get("data", [])
    return list(dict.fromkeys(share["ticker"] for share in found[:5] if share.get("ticker")))


def cached(source: str, query: str, ask: Callable[[], Any]) -> Any:
    """Give a public service's answer from this run, else from Tube's keeping, else ask it and keep the answer.

    :param source: who is asked, as Tube names it, such as wikidata_listings.
    :param query: what is asked.
    :param ask: asks the service; an error it raises is not kept.
    :returns: the answer.
    """
    if (source, query) in _answers:
        return _answers[(source, query)]
    address = f"{TUBE_LOOKUPS}/{source}?{urllib.parse.urlencode({'query': query})}"
    try:
        with urllib.request.urlopen(address, timeout=30) as response:
            answer = json.load(response)["answer"]
    except urllib.error.HTTPError as error:
        if error.code != 404:
            raise
        answer = ask()
        request = urllib.request.Request(
            address, method="PUT", data=json.dumps({"answer": answer}).encode(), headers={"Content-Type": "application/json"}
        )
        urllib.request.urlopen(request, timeout=30).close()
    _answers[(source, query)] = answer
    return answer


def yahoo_symbol(ticker: str, suffix: str) -> str:
    """Write a ticker as Yahoo spells it on its exchange.

    :param ticker: the ticker as the exchange spells it, such as BRK.B or 700.
    :param suffix: Yahoo's suffix for the exchange, such as .WA; empty for the US.
    :returns: the symbol, such as BRK-B or 0700.HK.
    """
    if suffix == ".HK":
        ticker = ticker.zfill(4)
    return ticker.replace(".", "-") + suffix


def verified(symbols: list[str]) -> list[dict[str, str]]:
    """Keep the symbols Yahoo knows, in the form its search gives them.

    :param symbols: Yahoo symbols, such as PKO.WA.
    :returns: the listings, each with Yahoo's name and exchange.
    """
    return [listing for symbol in symbols for listing in search_once(symbol) if listing["symbol"] == symbol]


def call_json(url: str) -> Any:
    """Read JSON from a public service that wants to know who calls.

    :param url: the address.
    :returns: the answer.
    """
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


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
    # Yahoo finds "cyber_Folks" but not "Cyber Folks" or "Cyber-Folks": a company's own spelling may join its words.
    # It finds nothing for "Synektik S.A." or "ING Bank Śląski", but "Synektik" and "ING Bank Slaski"
    spaced = re.sub(r"[\s-]+", " ", name)
    queries = [name, spaced.replace(" ", "_"), spaced.replace(" ", ""), bare(name), ticker]
    return merge(*(search_once(query) for query in dict.fromkeys(query for query in queries if query)))


def prefixes(name: str) -> list[str]:
    """Give ever shorter beginnings of a name's first word, to search by.

    :param name: the company's name, as the creator said it.
    :returns: the beginnings, longest first, none shorter than SHORTEST_PREFIX.
    """
    first = (name.split() or [""])[0]
    return [first[:length] for length in range(len(first) - 1, SHORTEST_PREFIX - 1, -1)]


def search_once(query: str) -> list[dict[str, str]]:
    """Search Yahoo Finance once, or take its answer from this run or Tube's keeping.

    :param query: what to search for.
    :returns: listed shares and funds, in Yahoo's order.
    """
    return cached("yahoo_search", query, lambda: ask_yahoo(query))


def ask_yahoo(query: str) -> list[dict[str, str]]:
    """Search Yahoo Finance.

    :param query: what to search for.
    :returns: listed shares and funds, in Yahoo's order.
    """
    return [
        {
            "symbol": quote["symbol"],
            "name": quote.get("longname") or quote.get("shortname") or "",
            "exchange": quote.get("exchDisp") or quote.get("exchange") or "",
            "type": quote["quoteType"],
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


def same_company(said: str, listing: dict[str, str]) -> bool:
    """Say whether a listing is the company the creator named.

    :param said: the name as the creator said it.
    :param listing: the listing, with its registered name and type.
    :returns: True when the listing's name starts with the said one's words, each spelled nearly the same, or is
        the said name with its spaces left out or put in, legal words left out either way. A fund only when its
        name is the said one in full: "Google DeepMind AI Lab Ecosystem", an ETF, is not Google.
    """
    said_words, listed_words = words(said), words(listing["name"])
    if not said_words:
        return False
    if listing.get("type") == FUND:
        return joined(said) == joined(listing["name"])
    by_word = len(listed_words) >= len(said_words) and all(
        similar(said_word, listed_word) for said_word, listed_word in zip(said_words, listed_words, strict=False)
    )
    # "Cyberfolks" is cyber_Folks: whole beginnings of the listed name, without spaces, against the said one's
    by_beginning = any(similar(joined(said), "".join(listed_words[:count])) for count in range(1, len(listed_words) + 1))
    return by_word or by_beginning


def similar(said: str, listed: str) -> bool:
    """Say whether two spellings are nearly the same.

    :param said: as the creator said it.
    :param listed: as the listing spells it.
    :returns: True when they differ by about one letter in eight or less.
    """
    return difflib.SequenceMatcher(None, said, listed).ratio() >= SIMILAR_ENOUGH


def letters(name: str) -> str:
    """Write a name as its letters and digits only, so spellings apart only by spaces, signs or accents read the same.

    :param name: a company name.
    :returns: its plain lower-case letters and digits, such as "cyberfolks" for "Cyber-Folks" and "cyber_Folks".
    """
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().casefold()
    return re.sub(r"[^a-z0-9]", "", plain)


def joined(name: str) -> str:
    """Write a name's words without spaces, so "cyber folks" and "Cyberfolks" read the same.

    :param name: a company name.
    :returns: its words, joined.
    """
    return "".join(words(name))


def bare(name: str) -> str:
    """Write a name as Yahoo's search finds it: plain letters, without legal or exchange words.

    :param name: a company name or a model's search.
    :returns: the name, such as "ING Bank Slaski" for "ING Bank Śląski S.A.".
    """
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    kept = [word for word in re.findall(r"[A-Za-z0-9_]+", plain) if word.casefold() not in LEGAL_WORDS | EXCHANGE_WORDS]
    return " ".join(kept)


def words(name: str) -> list[str]:
    """Split a name into plain lower-case words without accents or legal words.

    :param name: a company name.
    :returns: the words.
    """
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().casefold()
    # single letters are left out too: a share class, or the stray "I" some listings end with
    return [word for word in re.findall(r"[a-z0-9]+", plain) if word not in LEGAL_WORDS and len(word) > 1]
