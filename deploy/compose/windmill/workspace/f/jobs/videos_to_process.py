"""Picks the videos a reader should read: one chosen video, or those waiting in Tube."""

import json
import os
import urllib.parse
import urllib.request
from typing import Any


def main(
    reader: str, model: str, provider: str = "local", video_id: str = "", limit: int = 1, scope: str = "all"
) -> dict[str, Any]:
    """List the videos with what the reader reads, and the reader as Tube records it.

    :param reader: path of the script that reads them.
    :param model: model the reader is given.
    :param provider: who runs the model, as Tube names it.
    :param video_id: read only this video, also one already read; empty for the waiting ones.
    :param limit: at most this many waiting videos.
    :param scope: `new` for videos of the last week only, as on schedule; `all` also takes those on hold;
        `outdated` takes instead those processed with an older form.
    :returns: `reader` for Tube, and `videos`, each with its ID and the message for the reader.
    """
    if not model:
        # a flow started through the API gets no defaults, so its model input arrives empty
        raise ValueError("No model given: pass the flow's input `model`")
    # what shapes an answer here: the script's version (prompt and settings) and the model; Tube adds
    # the version of its form itself. A change to any of them is a new reader, whose failures count afresh
    script_hash = call_windmill(f"scripts/get/p/{reader}")["hash"]
    fingerprint = f"{reader}@{script_hash} {model}"
    reader_record = {"provider": provider, "model_requested": model, "fingerprint": fingerprint}
    if video_id:
        videos = [call_tube(f"videos/{video_id}/transcript")]
    else:
        # started through the API the flow passes no defaults, so an empty scope means all
        query = urllib.parse.urlencode({"fingerprint": fingerprint, "scope": scope or "all"})
        videos = call_tube(f"videos/waiting?{query}")[:limit]
    return {"reader": reader_record, "videos": [{"id": video["id"], "message": to_message(video)} for video in videos]}


def to_message(video: dict[str, Any]) -> str:
    """Write a video as the reader's message, the same way Tube wrote it for its own model.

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
