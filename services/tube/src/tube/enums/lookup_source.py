from enum import StrEnum


class LookupSource(StrEnum):
    """A public service the company check asks, whose answers Tube keeps for a while."""

    YAHOO_SEARCH = "yahoo_search"
    WIKIDATA_LISTINGS = "wikidata_listings"
    OPENFIGI_SEARCH = "openfigi_search"
