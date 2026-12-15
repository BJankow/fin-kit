"""Says whether the model server answers, so a flow can skip its model steps instead of failing them."""

import urllib.request
from typing import TypedDict


class customai(TypedDict):  # lower case: Windmill finds the resource type by this name
    """The model server, filled by Windmill from a resource."""

    base_url: str
    api_key: str


def main(server: customai) -> bool:
    """Ask the server for its models.

    :param server: where it listens.
    :returns: whether it answered within a few seconds.
    """
    request = urllib.request.Request(
        f"{server['base_url'].rstrip('/')}/models", headers={"Authorization": f"Bearer {server['api_key']}"}
    )
    try:
        # the list only, so no model gets loaded
        with urllib.request.urlopen(request, timeout=5):
            return True
    except OSError:
        return False
