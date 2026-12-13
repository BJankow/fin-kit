from fastapi import HTTPException, status


class ChannelNotFoundHttp(HTTPException):
    """404: the link leads to no YouTube channel."""

    def __init__(self) -> None:
        """Set the status and message."""
        super().__init__(
            status.HTTP_404_NOT_FOUND, "No YouTube channel found. Paste a link such as https://www.youtube.com/@name."
        )
