"""Claims the next video for a reader in Tube, so no other run reads it at the same time."""

import json
import os
import urllib.request
from typing import Any


def main(reader: dict[str, Any], scope: str = "all", video_id: str = "") -> dict[str, Any] | None:
    """Ask Tube for the next video to read and hold it for this run until its reading is saved.

    :param reader: the reader as Tube records it, with its fingerprint.
    :param scope: `new`, `all` or `outdated`, as the flow's input.
    :param video_id: this one video in place of the next waiting one; empty for the next.
    :returns: the video's ID and the message for the reader, or None when no free video waits.
    """
    # the whole run holds the video, not this step: its later steps read and save it
    job_id = os.environ.get("WM_ROOT_FLOW_JOB_ID") or os.environ["WM_JOB_ID"]
    body = {"job_id": job_id, "fingerprint": reader["fingerprint"], "scope": scope or "all", "video_id": video_id or None}
    request = urllib.request.Request(
        "http://tube:8000/api/videos/claims",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        video = json.load(response)
    if video is None:
        return None
    return {"id": video["id"], "message": to_message(video)}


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
