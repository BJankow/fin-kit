import json


def error_message(error: str | None) -> str | None:
    """Shorten a stored error to its message.

    :param error: the error as stored.
    :returns: its message when the runner stored it as JSON, as Windmill does; else the error as stored.
    """
    try:
        stored = json.loads(error or "")
    except json.JSONDecodeError:
        return error
    return stored.get("message", error) if isinstance(stored, dict) else error
