class CheckRunningError(Exception):
    """A check is already running, so another one would read the same videos twice."""
