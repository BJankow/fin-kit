"""Has a model pick which stock listing a creator meant, among those Yahoo Finance found; it cannot name another."""

import json
import urllib.error
import urllib.request
from typing import Any, TypedDict

from f.jobs.companies_to_check import search

NONE = "none"

SEARCH_INSTRUCTIONS = """\
A creator talked about a company in a video. A search on Yahoo Finance found the listings below,
and none is clearly that company, or only listings away from its home exchange were found.
Suggest at most 2 more searches that could find it:

- the correct spelling, when the name looks misheard by automatic captions;
- the official or full name;
- the ticker of its home listing, such as CBF.WA for a company listed in Warsaw.

Suggest nothing when you do not know the company. Write the reason first.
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


class customai(TypedDict):  # lower case: Windmill finds the resource type by this name
    """The model server, filled by Windmill from a resource."""

    base_url: str
    api_key: str


def main(server: customai, model: str, company: dict[str, Any], reasoning_effort: str = "none") -> dict[str, Any]:
    """Ask the model which listing the creator meant.

    :param server: the model server.
    :param model: exact model name, as the server spells it.
    :param company: name, ticker, summary and candidates, as f/jobs/companies_to_check gives them.
    :param reasoning_effort: how hard it thinks; none for qwen3.8, which otherwise thinks without end.
    :returns: `reason`; `symbol`, one of the listings' or None; `searches`, the extra searches it asked for;
        `candidates`, every listing it chose from; `model_returned`, the model the server named.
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
            "reason": {"type": "string", "description": "Why one listing is, or none is, the company meant."},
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
        "reason": {"type": "string", "description": "Why these searches could find the company, or why none could."},
        "queries": {"type": "array", "items": {"type": "string"}, "maxItems": 2, "description": "At most 2 searches."},
    },
    "required": ["reason", "queries"],
    "additionalProperties": False,
}


def describe(company: dict[str, Any], candidates: list[dict[str, str]]) -> str:
    """Write what the model needs to know about a company and its listings.

    :param company: name, ticker and summary, as f/jobs/companies_to_check gives them.
    :param candidates: the listings found so far.
    :returns: the message, as JSON.
    """
    return json.dumps(
        {
            "company as named by a reader": company["name"],
            "ticker as guessed by a reader": company["ticker"],
            "what the video says about it": company["summary"],
            "listings found": candidates,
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
