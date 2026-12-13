from typing import Protocol

from .schemas import LlmReply, VideoText


class LlmClient(Protocol):
    """What the service needs from a provider; a new one implements this."""

    async def read_video(self, video_text: VideoText) -> LlmReply:
        """Read one video.

        :param video_text: the transcript and what is known about the video.
        :returns: the answer, with quotes not checked yet.
        :raises LlmUnavailableError: when the provider could not be asked.
        :raises ExtractionFailedError: when it gave no usable answer for this video.
        """
        ...

    async def close(self) -> None:
        """Close the connection to the provider."""
        ...
