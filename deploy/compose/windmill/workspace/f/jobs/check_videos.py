"""Has Tube check its followed channels once: new videos, their captions, and reading them with the LLM."""

import json
import urllib.error
import urllib.request
from typing import Any


def main() -> dict[str, Any]:
    """Run one check in Tube and wait until it is done.

    :returns: how many channels, new videos, transcripts, read and failed videos.
    """
    request = urllib.request.Request(
        "http://tube:8000/api/checks", method="POST", headers={"X-Tube-Action": "check"}
    )
    try:
        # 2 hours of silence, and Tube says nothing until the check is done, so this bounds the check:
        # without it a Tube restart left the run waiting forever and blocked every other job
        with urllib.request.urlopen(request, timeout=2 * 60 * 60) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        # Tube's own message, so the failed run says why instead of only the status
        raise RuntimeError(f"Tube answered {error.code}: {error.read().decode()}") from error
