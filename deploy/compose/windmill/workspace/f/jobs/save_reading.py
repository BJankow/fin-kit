"""Saves what an agent read from a video in Tube, or that it gave no usable answer."""

import json
import urllib.error
import urllib.request
from typing import Any


def main(video_id: str, reader: dict[str, Any], agent_step: dict[str, Any]) -> dict[str, Any]:
    """Send the agent's answer to Tube, which drops quotes it cannot find in the transcript.

    :param video_id: YouTube video ID.
    :param reader: the reader as Tube records it.
    :param agent_step: the agent step's result: its output, or the error Windmill put in its place.
    :returns: what Tube kept, or the failure it recorded.
    """
    if "error" in agent_step:
        return save_failure(video_id, reader, json.dumps(agent_step["error"])[:2000])
    body = {
        "reader": reader,
        # the agent's result does not say which model answered, so the one asked for stands in
        "model_returned": reader["model_requested"],
        "insight_draft": agent_step["output"],
    }
    try:
        checked = call_tube("PUT", f"videos/{video_id}/extraction", body)
    except urllib.error.HTTPError as error:
        if error.code != 422:
            raise RuntimeError(f"Tube answered {error.code}: {error.read().decode()}") from error
        # the answer broke the schema: the video's fault, counted so it is not retried forever
        return save_failure(video_id, reader, f"the answer does not fit the JSON fields: {error.read().decode()}"[:2000])
    return {
        "saved": "extraction",
        "companies": [company["name"] for company in checked["insight"]["companies"]],
        "quotes_total": checked["quotes_total"],
        "rejected_quotes": checked["rejected_quotes"],
    }


def save_failure(video_id: str, reader: dict[str, Any], error: str) -> dict[str, Any]:
    """Record in Tube that the agent gave no usable answer.

    :param video_id: YouTube video ID.
    :param reader: the reader as Tube records it.
    :param error: what went wrong.
    :returns: what was recorded.
    """
    call_tube("POST", f"videos/{video_id}/failures", {"reader": reader, "error": error})
    return {"saved": "failure", "error": error}


def call_tube(method: str, path: str, body: dict[str, Any]) -> Any:
    """Send JSON to Tube's API.

    :param method: PUT or POST.
    :param path: the address after /api/.
    :param body: what to send.
    :returns: the decoded JSON, or None when Tube answers with no content.
    """
    request = urllib.request.Request(
        f"http://tube:8000/api/{path}",
        method=method,
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        content = response.read()
        return json.loads(content) if content else None
