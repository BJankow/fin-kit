from fastapi import HTTPException, status


class WindmillUnavailableHttp(HTTPException):
    """502: Windmill does not answer or refuses Tube's token."""

    def __init__(self) -> None:
        """Set the status and message."""
        super().__init__(status.HTTP_502_BAD_GATEWAY, "Windmill does not answer, or refuses Tube's token.")
