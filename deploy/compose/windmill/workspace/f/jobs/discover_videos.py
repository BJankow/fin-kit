"""Has Tube discover its followed channels' new videos once, with their captions. Processing them is f/jobs/process_videos."""

import json
import urllib.error
import urllib.request
from typing import Any


def main() -> dict[str, Any]:
    """Run one discovery in Tube and wait until it is done.

    :returns: how many channels, new videos and transcripts.
    """
    request = urllib.request.Request(
        "http://tube:8000/api/discoveries", method="POST", headers={"X-Tube-Action": "discover"}
    )
    try:
        # 2 hours of silence, and Tube says nothing until the discovery is done, so this bounds it:
        # without it a Tube restart left the run waiting forever and blocked every other job
        with urllib.request.urlopen(request, timeout=2 * 60 * 60) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        # Tube's own message, so the failed run says why instead of only the status
        raise RuntimeError(f"Tube answered {error.code}: {error.read().decode()}") from error
