class VideoClaimedError(Exception):
    """A job holds the video now, processing it; a second would read it twice."""
