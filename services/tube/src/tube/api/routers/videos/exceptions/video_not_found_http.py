from fastapi import HTTPException, status


class VideoNotFoundHttp(HTTPException):
    """404: no such video is stored."""

    def __init__(self) -> None:
        """Set the status and message."""
        super().__init__(status.HTTP_404_NOT_FOUND, "No such video is stored.")
