from datetime import UTC, datetime


def ago(moment: datetime) -> str:
    """Say how long ago a moment was, as a person would.

    :param moment: the moment, with its time zone.
    :returns: such as "5 min ago", "3 h ago" or "2 days ago".
    """
    minutes = int((datetime.now(UTC) - moment).total_seconds() // 60)
    if minutes < 1:
        return "just now"
    if minutes < 60:
        return f"{minutes} min ago"
    if minutes < 48 * 60:
        return f"{minutes // 60} h ago"
    return f"{minutes // (24 * 60)} days ago"
