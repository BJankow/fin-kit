class YoutubeUnavailableError(Exception):
    """The feed or transcript could not be downloaded now; worth trying again later."""
