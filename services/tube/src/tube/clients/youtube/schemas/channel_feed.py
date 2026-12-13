from pydantic import BaseModel, Field

from .feed_video import FeedVideo


class ChannelFeed(BaseModel):
    """A channel and its newest videos."""

    channel_id: str = Field(..., description="YouTube channel ID.")
    name: str = Field(..., description="Name of the channel.")
    videos: list[FeedVideo] = Field(..., description="Up to 15 newest videos, without Shorts.")
