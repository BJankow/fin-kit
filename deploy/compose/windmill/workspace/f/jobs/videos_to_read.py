"""Picks the videos an agent should read: one chosen video, or those waiting in Tube."""

import json
import os
import urllib.parse
import urllib.request
from typing import Any

# Windmill's provider kinds, as Tube names providers
PROVIDERS = {"customai": "local", "anthropic": "claude", "openai": "openai", "openrouter": "openrouter", "googleai": "gemini"}


def main(agent: str, video_id: str = "", limit: int = 1) -> dict[str, Any]:
    """List the videos with what the agent reads, and the reader as Tube records it.

    :param agent: path of the agent that reads them; its current version decides which failures count.
    :param video_id: read only this video, also one already read; empty for the waiting ones.
    :param limit: at most this many waiting videos.
    :returns: `reader` for Tube, and `videos`, each with its ID and the message for the agent.
    """
    latest = max(call_windmill(f"resources/history/p/{agent}")["versions"], key=lambda version: version["version"])
    provider = call_windmill(f"resources/history/v/{latest['id']}")["value"]["provider"]
    fingerprint = f"{agent}@{latest['version']}"
    reader = {"provider": PROVIDERS[provider["kind"]], "model_requested": provider["model"], "fingerprint": fingerprint}
    if video_id:
        videos = [call_tube(f"videos/{video_id}/transcript")]
    else:
        videos = call_tube(f"videos/waiting?fingerprint={urllib.parse.quote(fingerprint)}")[:limit]
    return {"reader": reader, "videos": [{"id": video["id"], "message": to_message(video)} for video in videos]}


def to_message(video: dict[str, Any]) -> str:
    """Write a video as the agent's message, the same way Tube wrote it for its own model.

    :param video: the video as Tube's API returns it.
    :returns: what is known about the video, then the transcript.
    """
    return (
        f"Title: {video['title']}\n"
        f"Channel: {video['creator_name']}\n"
        f"Published: {video['published_on']}\n\n"
        f"<transcript>\n{video['transcript']}\n</transcript>"
    )


def call_tube(path: str) -> Any:
    """Read from Tube's API.

    :param path: the address after /api/.
    :returns: the decoded JSON.
    """
    with urllib.request.urlopen(f"http://tube:8000/api/{path}", timeout=30) as response:
        return json.load(response)


def call_windmill(path: str) -> Any:
    """Read from Windmill's API with the job's own rights.

    :param path: the address inside this workspace.
    :returns: the decoded JSON.
    """
    request = urllib.request.Request(
        f"{os.environ['BASE_INTERNAL_URL']}/api/w/{os.environ['WM_WORKSPACE']}/{path}",
        headers={"Authorization": f"Bearer {os.environ['WM_TOKEN']}"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)
