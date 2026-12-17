from enum import StrEnum


class DiscoveryStep(StrEnum):
    """What a discovery is doing now."""

    # the hourly one: each followed channel's feed
    FEEDS = "feeds"
    # a date span: each candidate video's own page, for its exact day
    PAGES = "pages"
    CAPTIONS = "captions"
    ICONS = "icons"
