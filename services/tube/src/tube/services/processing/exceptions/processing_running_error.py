class ProcessingRunningError(Exception):
    """A processing run is already going or due: a second would share the card and take the same videos."""
