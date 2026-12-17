"""Saves what a reader read from a video in Tube, or that it gave no usable answer."""

import json
import os
import urllib.error
import urllib.request
from typing import Any


def main(video_id: str, reader: dict[str, Any], reader_step: dict[str, Any]) -> dict[str, Any]:
    """Send the reader's answer to Tube, which drops quotes it cannot find in the transcript.

    :param video_id: YouTube video ID.
    :param reader: the reader as Tube records it.
    :param reader_step: the reader step's result: its output, or the error Windmill put in its place.
    :returns: what Tube kept, or the failure it recorded.
    """
    if "error" in reader_step:
        return save_failure(video_id, reader, json.dumps(reader_step["error"])[:2000])
    body = {
        "reader": reader,
        "model_returned": reader_step["model_returned"],
        "insight_draft": reader_step["output"],
        "duration_ms": reader_duration_ms(),
        "job_id": run_id(),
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


def run_id() -> str:
    """Name the run this step belongs to, as claim_video names the run that holds the video.

    :returns: the whole run's job ID, so Tube's Jobs tab lists the video under that run.
    """
    return os.environ.get("WM_ROOT_FLOW_JOB_ID") or os.environ["WM_JOB_ID"]


def reader_duration_ms() -> int | None:
    """Ask Windmill how long the reader step of this loop turn ran: its run, not its wait for the graphics card.

    :returns: milliseconds; None when Windmill cannot tell, since a missing time must not lose the reading.
    """
    # the reader measuring itself would change its script, so its fingerprint, and mark every result outdated
    try:
        turn = call_windmill(f"jobs_u/get/{os.environ['WM_FLOW_JOB_ID']}")
        reader_job = next(module["job"] for module in turn["flow_status"]["modules"] if module["id"] == "reader")
        return call_windmill(f"jobs_u/completed/get/{reader_job}")["duration_ms"]
    except (KeyError, StopIteration, urllib.error.URLError) as error:
        print(f"no reading time: {error!r}")
        return None


def call_windmill(path: str) -> Any:
    """Read from Windmill's API with this job's own token.

    :param path: the address after the workspace.
    :returns: the decoded JSON.
    """
    request = urllib.request.Request(
        f"{os.environ['BASE_INTERNAL_URL']}/api/w/{os.environ['WM_WORKSPACE']}/{path}",
        headers={"Authorization": f"Bearer {os.environ['WM_TOKEN']}"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def save_failure(video_id: str, reader: dict[str, Any], error: str) -> dict[str, Any]:
    """Record in Tube that the reader gave no usable answer.

    :param video_id: YouTube video ID.
    :param reader: the reader as Tube records it.
    :param error: what went wrong.
    :returns: what was recorded.
    """
    try:
        call_tube("POST", f"videos/{video_id}/failures", {"reader": reader, "error": error, "job_id": run_id()})
    except urllib.error.HTTPError as http_error:
        raise RuntimeError(f"Tube answered {http_error.code}: {http_error.read().decode()}") from http_error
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
