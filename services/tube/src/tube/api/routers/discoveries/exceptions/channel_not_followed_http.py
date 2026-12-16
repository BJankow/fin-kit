from fastapi import HTTPException, status


class ChannelNotFollowedHttp(HTTPException):
    """404: the channel is not followed."""

    def __init__(self) -> None:
        """Set the status and message."""
        super().__init__(status.HTTP_404_NOT_FOUND, "This channel is not followed.")
