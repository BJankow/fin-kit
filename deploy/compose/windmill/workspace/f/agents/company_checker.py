"""Has a model pick which stock listing a creator meant, among those Yahoo Finance found; it cannot name another."""

import json
import urllib.error
import urllib.request
from typing import Any, TypedDict

INSTRUCTIONS = """\
A creator talked about a company in a video. A search on Yahoo Finance found the listings below.
Pick the listing of the company the creator meant.

- Choose only from the listings given. Never answer with a symbol that is not among them.
- Choose null when no listing is clearly that company: a similar name is not enough.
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
    :returns: `reason`; `symbol`, one of the candidates' or None; `model_returned`, the model the server named.
    """
    symbols = [candidate["symbol"] for candidate in company["candidates"]]
    # reason before symbol: a choice written first is a guess the reason then defends
    schema = {
        "type": "object",
        "properties": {
            "reason": {"type": "string", "description": "Why this listing is, or none is, the company meant."},
            "symbol": {"enum": [*symbols, None], "description": "Symbol of the listing meant, or null for none."},
        },
        "required": ["reason", "symbol"],
        "additionalProperties": False,
    }
    message = json.dumps(
        {
            "company as said": company["name"],
            "ticker as guessed by a reader": company["ticker"],
            "what the video says about it": company["summary"],
            "listings found": company["candidates"],
        },
        ensure_ascii=False,
        indent=2,
    )
    body = {
        "model": model,
        "messages": [{"role": "system", "content": INSTRUCTIONS}, {"role": "user", "content": message}],
        "response_format": {"type": "json_schema", "json_schema": {"name": "listing", "strict": True, "schema": schema}},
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
    answer = json.loads(completion["choices"][0]["message"]["content"])
    # checked again here, not trusted to the server's schema support: an invented symbol must never pass
    if answer["symbol"] is not None and answer["symbol"] not in symbols:
        raise RuntimeError(f"the model named {answer['symbol']}, which is not among the listings found")
    return {"reason": answer["reason"], "symbol": answer["symbol"], "model_returned": completion["model"]}
