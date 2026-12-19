"""Has a model pick which stock listing a creator meant, among those Yahoo Finance found, then check that the
listing's business fits what the video says; it cannot name another listing."""

import json
import urllib.error
import urllib.request
from typing import Any, TypedDict

from f.jobs.companies_to_check import search, words
from f.jobs.save_company_profile import fetch

NONE = "none"
CONTRADICTS = "contradicts"
# Yahoo's descriptions run to a few thousand characters; the first part says what the company does
DESCRIPTION_LENGTH = 1500
# a reason left unbounded once ran to the token limit, cut off mid-string
REASON_LENGTH = 800

SEARCH_INSTRUCTIONS = """\
A creator talked about a company in a video. A search on Yahoo Finance found the listings below,
and none is clearly that company, or only listings away from its home exchange were found.
Listings ruled out, if any, were checked and are not that company: what the video says about it
clashes with what they do. Suggest at most 2 more searches that could find it:

- the correct spelling, when the name looks misheard by automatic captions;
- the official or full name;
- the ticker of its home listing, such as CBF.WA for a company listed in Warsaw.

Each search is only a name or only a ticker: no exchange, country or words like "ticker" or
"stock". Suggest nothing when you do not know the company. Write the reason first.
"""

INSTRUCTIONS = """\
A creator talked about a company in a video. A search on Yahoo Finance found the listings below.
Pick the listing of the company the creator meant.

- Choose only from the listings given. Never answer with a symbol that is not among them.
- Answer is_match false and symbol "none" when no listing is clearly that company: a similar name
  is not enough.
- When the company has several listings, prefer its home exchange.
- Write the reason first, then the symbol.
"""

# the rules sit here, not only in the schema: the local server holds the answer to the schema's shape, but
# the model never reads its descriptions, and with only those it answered "different" on every point
FIT_INSTRUCTIONS = """\
A creator talked about a company in a video, and a stock listing was matched to it by name.
Check whether the listing can be that company.

1. video_says: in a few words, what the video says the company is or does, and where; "nothing"
   when it says nothing about that.
2. listing_says: in a few words, what the listing's description says it does, and where.
3. Compare them on three points, each "same", "different" or "unclear":
   - country: "different" only when the video places the company in another country than the
     listing. When the video does not say where, "unclear".
   - business: "different" only when the two cannot be one company, such as a bank against a
     software maker. A product, a brand, a subsidiary, a distributor of another firm's goods or one
     part of the listing's business counts as "same".
   - security: "different" only when one side is a company and the other a fund, ETF or index
     named after it. Two companies are "same".

Most matches by name are right: answer "different" only on a clear clash, never on a missing detail.
"""

SAME, DIFFERENT, UNCLEAR = "same", "different", "unclear"
# a short note per side, so the model states the evidence instead of arguing towards a verdict: an 800-character
# reason once wandered off to another company's name, ran out and ended on "contradicts" for Synektik
NOTE_LENGTH = 300
COMPARISON = {"enum": [SAME, DIFFERENT, UNCLEAR]}
FIT_SCHEMA = {
    "type": "object",
    "properties": {
        "video_says": {
            "type": "string",
            "maxLength": NOTE_LENGTH,
            "description": "What the video says the company is or does, and where; 'nothing' when it says nothing.",
        },
        "listing_says": {
            "type": "string",
            "maxLength": NOTE_LENGTH,
            "description": "What the listing's description says it does, and where it is based.",
        },
        "country": {
            **COMPARISON,
            "description": "different only when the video places the company in another country than the listing.",
        },
        "business": {
            **COMPARISON,
            "description": (
                "different only when the businesses cannot be one company, such as a bank against a software maker. "
                "A product, a brand, a subsidiary, a distributor of another firm's goods or a part of the listing's "
                "business is the same."
            ),
        },
        "security": {
            **COMPARISON,
            "description": "different when one side is a company and the other a fund, ETF or index named after it.",
        },
    },
    "required": ["video_says", "listing_says", "country", "business", "security"],
    "additionalProperties": False,
}


class customai(TypedDict):  # lower case: Windmill finds the resource type by this name
    """The model server, filled by Windmill from a resource."""

    base_url: str
    api_key: str


def main(server: customai, model: str, company: dict[str, Any], reasoning_effort: str = "none") -> dict[str, Any]:
    """Ask the model which listing the creator meant, then whether its business fits what the video says.

    :param server: the model server.
    :param model: exact model name, as the server spells it.
    :param company: name, ticker, summary, candidates and the `symbol` matched by name, if any, as
        f/jobs/companies_to_check gives them.
    :param reasoning_effort: how hard it thinks; none for qwen3.8, which otherwise thinks without end.
    :returns: `reason`; `symbol`, one of the listings' or None; `searches`, the extra searches it asked for;
        `candidates`, every listing it chose from; `fit`, the check of the listing's business, None when no
        listing was picked; `model_returned`, the model the server named.
    """
    if company["symbol"]:
        # the name matched one company but the reader's ticker did not back it: only what it does is checked
        pick = {
            "reason": "The name matched one company.",
            "is_match": True,
            "symbol": company["symbol"],
            "searches": None,
            "candidates": company["candidates"],
            "model_returned": None,
        }
    else:
        pick = choose(server, model, {**company, "ruled_out": []}, reasoning_effort)
    if pick["symbol"] is None:
        return {**pick, "fit": None}
    fit = check_fit(server, model, company, pick["symbol"], reasoning_effort)
    if fit["fit"] != CONTRADICTS or not company["symbol"]:
        # unclear passes: the name already matched, and a short mention says too little to reject on
        symbol = None if fit["fit"] == CONTRADICTS else pick["symbol"]
        return {**pick, "symbol": symbol, "fit": fit, "model_returned": fit["model_returned"]}
    # a namesake matched by name ("Synectic" found Synectics plc, not Synektik): one more search, the model told
    # what it ruled out; it never rules out what it picked itself, which already had its searches
    rejected = next(candidate for candidate in company["candidates"] if candidate["symbol"] == pick["symbol"])
    others = [candidate for candidate in company["candidates"] if words(candidate["name"]) != words(rejected["name"])]
    ruled_out = [{"listing": rejected["name"], "it does": fit["listing_says"], "the video says": fit["video_says"]}]
    pick = choose(server, model, {**company, "candidates": others, "ruled_out": ruled_out}, reasoning_effort)
    if pick["symbol"] is None:
        return {**pick, "fit": fit}
    fit = check_fit(server, model, company, pick["symbol"], reasoning_effort)
    symbol = None if fit["fit"] == CONTRADICTS else pick["symbol"]
    return {**pick, "symbol": symbol, "fit": fit, "model_returned": fit["model_returned"]}


def check_fit(server: customai, model: str, company: dict[str, Any], symbol: str, reasoning_effort: str) -> dict[str, Any]:
    """Ask the model whether a listing's business fits what the video says, and decide it.

    :param server: the model server.
    :param model: exact model name, as the server spells it.
    :param company: name and summary, as f/jobs/companies_to_check gives them.
    :param symbol: the listing picked.
    :param reasoning_effort: how hard it thinks.
    :returns: the model's comparisons, with `fit` decided from them.
    """
    answer = ask(server, model, reasoning_effort, FIT_INSTRUCTIONS, describe_fit(company, fetch(symbol)), FIT_SCHEMA)
    return {**answer, "fit": verdict(answer)}


def verdict(answer: dict[str, Any]) -> str:
    """Decide from the model's three comparisons whether the listing is the company.

    :param answer: the fit check's answer.
    :returns: contradicts when any point differs; fits when all are the same; else unclear.
    """
    points = [answer["country"], answer["business"], answer["security"]]
    if DIFFERENT in points:
        return CONTRADICTS
    return "fits" if all(point == SAME for point in points) else UNCLEAR


def choose(server: customai, model: str, company: dict[str, Any], reasoning_effort: str) -> dict[str, Any]:
    """Ask the model for more searches, then which listing the creator meant.

    :param server: the model server.
    :param model: exact model name, as the server spells it.
    :param company: name, ticker, summary and candidates, as f/jobs/companies_to_check gives them, and the
        listings `ruled_out` already.
    :param reasoning_effort: how hard it thinks.
    :returns: `reason`, `is_match`, `symbol` (None when none fits), `searches`, `candidates` and `model_returned`.
    """
    candidates = list(company["candidates"])
    queries = ask(server, model, reasoning_effort, SEARCH_INSTRUCTIONS, describe(company, candidates), QUERIES_SCHEMA)
    for query in queries["queries"][:2]:
        known = {candidate["symbol"] for candidate in candidates}
        candidates += [candidate for candidate in search(query, None) if candidate["symbol"] not in known]
    symbols = [candidate["symbol"] for candidate in candidates]
    # reason, then the verdict, then the pick: a choice written first is a guess the reason then defends.
    # "none" is a word, not null: the local server's grammar let a pick through after a reason saying none fit
    schema = {
        "type": "object",
        "properties": {
            "reason": {"type": "string", "maxLength": REASON_LENGTH, "description": "Why one listing is, or none is, the company meant."},
            "is_match": {"type": "boolean", "description": "true only when one listing is clearly that company."},
            "symbol": {"enum": [*symbols, NONE], "description": f"Symbol of that listing; {NONE} when is_match is false."},
        },
        "required": ["reason", "is_match", "symbol"],
        "additionalProperties": False,
    }
    answer = ask(server, model, reasoning_effort, INSTRUCTIONS, describe(company, candidates), schema)
    # checked here, not trusted to the server's schema support: an invented symbol must never pass
    if answer["symbol"] != NONE and answer["symbol"] not in symbols:
        raise RuntimeError(f"the model named {answer['symbol']}, which is not among the listings found")
    # a pick that contradicts the model's own verdict counts as none
    symbol = answer["symbol"] if answer["is_match"] and answer["symbol"] != NONE else None
    return {
        "reason": answer["reason"],
        "is_match": answer["is_match"],
        "symbol": symbol,
        "searches": queries,
        "candidates": candidates,
        "model_returned": answer["model_returned"],
    }


QUERIES_SCHEMA = {
    "type": "object",
    "properties": {
        "reason": {"type": "string", "maxLength": REASON_LENGTH, "description": "Why these searches could find the company, or why none could."},
        "queries": {"type": "array", "items": {"type": "string"}, "maxItems": 2, "description": "At most 2 searches."},
    },
    "required": ["reason", "queries"],
    "additionalProperties": False,
}


def describe(company: dict[str, Any], candidates: list[dict[str, str]]) -> str:
    """Write what the model needs to know about a company and its listings.

    :param company: name, ticker and summary, as f/jobs/companies_to_check gives them, and the listings
        `ruled_out` already.
    :param candidates: the listings found so far.
    :returns: the message, as JSON.
    """
    return json.dumps(
        {
            "company as named by a reader": company["name"],
            "ticker as guessed by a reader": company["ticker"],
            "what the video says about it": company["summary"],
            "listings ruled out": company["ruled_out"],
            "listings found": candidates,
        },
        ensure_ascii=False,
        indent=2,
    )


def describe_fit(company: dict[str, Any], profile: dict[str, Any]) -> str:
    """Write what the video says about a company next to what the stock data says about a listing.

    :param company: name and summary, as f/jobs/companies_to_check gives them.
    :param profile: the listing's profile, as f/jobs/save_company_profile fetches it.
    :returns: the message, as JSON.
    """
    return json.dumps(
        {
            "company as named by a reader": company["name"],
            "what the video says about it": company["summary"],
            "listing": {
                "symbol": profile["symbol"],
                "name": profile["name"],
                "exchange": profile["exchange"],
                "sector": profile["sector"],
                "industry": profile["industry"],
                "description": (profile["description"] or "")[:DESCRIPTION_LENGTH],
            },
        },
        ensure_ascii=False,
        indent=2,
    )


def ask(
    server: customai, model: str, reasoning_effort: str, instructions: str, message: str, schema: dict[str, Any]
) -> dict[str, Any]:
    """Ask the model and read its answer in the given form.

    :param server: the model server.
    :param model: exact model name, as the server spells it.
    :param reasoning_effort: how hard it thinks.
    :param instructions: the system prompt.
    :param message: what the model reads.
    :param schema: the form of the answer.
    :returns: the answer, with `model_returned`, the model the server named.
    """
    body = {
        "model": model,
        "messages": [{"role": "system", "content": instructions}, {"role": "user", "content": message}],
        "response_format": {"type": "json_schema", "json_schema": {"name": "answer", "strict": True, "schema": schema}},
        "reasoning_effort": reasoning_effort,
        "max_tokens": 1000,
    }
    request = urllib.request.Request(
        f"{server['base_url'].rstrip('/')}/chat/completions",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {server['api_key']}"},
    )
    try:
        with urllib.request.urlopen(request, timeout=10 * 60) as response:
            completion = json.load(response)
    except urllib.error.HTTPError as error:
        raise RuntimeError(f"The model server answered {error.code}: {error.read().decode()}") from error
    return {**json.loads(completion["choices"][0]["message"]["content"]), "model_returned": completion["model"]}
