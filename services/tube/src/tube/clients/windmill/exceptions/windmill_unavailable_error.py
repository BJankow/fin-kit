class WindmillUnavailableError(Exception):
    """Windmill does not answer, or refuses the request: it is down, or the token lacks a scope."""
