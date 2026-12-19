from fastapi import HTTPException, status


class LookupNotKeptHttp(HTTPException):
    """404: no answer to this question is kept, or it is too old."""

    def __init__(self) -> None:
        """Set the status and message."""
        super().__init__(status.HTTP_404_NOT_FOUND, "No recent answer is kept for this question.")
