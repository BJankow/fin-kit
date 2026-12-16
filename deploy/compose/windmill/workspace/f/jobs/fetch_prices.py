"""Fetches daily closing prices from Yahoo Finance for the listings Tube is missing days of, and saves them in Tube."""

import json
import math
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

import yfinance

SOURCE = "yahoo_finance"


def main() -> dict[str, Any]:
    """Fill every listing's missing days.

    :returns: `fetched`, how many days each listing got; `failed`, the listings Yahoo gave no answer for.
    :raises RuntimeError: when a listing failed, after trying all the others.
    """
    with urllib.request.urlopen("http://tube:8000/api/prices/waiting", timeout=30) as response:
        waiting = json.load(response)
    fetched, failed = {}, {}
    for price_to_fetch in waiting:
        symbol = price_to_fetch["symbol"]
        try:
            daily_prices = fetch(symbol, price_to_fetch["since"])
            save(symbol, daily_prices)
            fetched[symbol] = len(daily_prices)
        except Exception as error:  # noqa: BLE001 - one listing's failure must not stop the others
            failed[symbol] = str(error)
    if failed:
        raise RuntimeError(f"no prices for {sorted(failed)}: {failed}; saved for {fetched}")
    return {"fetched": fetched, "failed": failed}


def fetch(symbol: str, since: str) -> list[dict[str, Any]]:
    """Fetch a listing's daily closes from a day on.

    :param symbol: the listing's symbol on Yahoo Finance.
    :param since: the first day, as YYYY-MM-DD.
    :returns: one price per trading day, in Tube's form.
    """
    # auto_adjust off: Close as traded, and Adj Close beside it for measuring returns
    history = yfinance.Ticker(symbol).history(start=since, auto_adjust=False, actions=False, raise_errors=True)
    return [
        # the index is in the exchange's own time zone, so its date is the trading day there
        {"day": day.date().isoformat(), "close": float(row["Close"]), "adjusted_close": float(row["Adj Close"])}
        for day, row in history.iterrows()
        if not math.isnan(row["Close"]) and not math.isnan(row["Adj Close"])
    ]


def save(symbol: str, daily_prices: list[dict[str, Any]]) -> None:
    """Save a listing's prices in Tube.

    :param symbol: the listing's symbol on Yahoo Finance.
    :param daily_prices: one per trading day, in Tube's form.
    """
    request = urllib.request.Request(
        f"http://tube:8000/api/prices/{urllib.parse.quote(symbol, safe='')}",
        method="PUT",
        data=json.dumps({"source": SOURCE, "prices": daily_prices}).encode(),
        headers={"Content-Type": "application/json"},
    )
    try:
        urllib.request.urlopen(request, timeout=30).close()
    except urllib.error.HTTPError as error:
        raise RuntimeError(f"Tube answered {error.code}: {error.read().decode()}") from error
