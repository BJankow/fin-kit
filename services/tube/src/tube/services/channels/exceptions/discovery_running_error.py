class DiscoveryRunningError(Exception):
    """A discovery is already running, so another one would look for the same videos twice."""
