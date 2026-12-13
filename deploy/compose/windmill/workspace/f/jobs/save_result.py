"""Saves an agent's answer together with the version of the agent that gave it."""

import json
import os
import urllib.request
from typing import Any, TypedDict

import psycopg


class postgresql(TypedDict):  # lower case: Windmill finds the resource type by this name
    """The database to save to, filled by Windmill from a resource."""

    host: str
    port: int
    user: str
    password: str
    dbname: str


def main(database: postgresql, answer: str) -> dict[str, Any]:
    """Save the answer of the job's agent step.

    :param database: where the table `results` is.
    :param answer: what the agent answered.
    :returns: the answer with the agent, its version and its model.
    """
    flow = call(f"jobs_u/get/{os.environ['WM_FLOW_JOB_ID']}")
    agent = next(step["value"]["agent"] for step in flow["raw_flow"]["modules"] if step["value"]["type"] == "aiagent")
    version = find_version(agent, flow)
    model = version["value"]["provider"]["model"]
    with psycopg.connect(
        host=database["host"],
        port=database["port"],
        user=database["user"],
        password=database["password"],
        dbname=database["dbname"],
    ) as connection:
        connection.execute(
            "INSERT INTO results (job, run_id, agent, agent_version, model, answer) VALUES (%s, %s, %s, %s, %s, %s)",
            (flow["script_path"], flow["id"], agent, version["version"], model, answer),
        )
    return {"agent": agent, "agent_version": version["version"], "model": model, "answer": answer}


def find_version(agent: str, flow: dict[str, Any]) -> dict[str, Any]:
    """Find the version that was current when the agent started: it can be edited while it works.

    :param agent: the agent's path.
    :param flow: the running job, as Windmill's API returns it.
    :returns: the version, with the agent's settings in `value`.
    """
    steps = [call(f"jobs_u/get/{step['job']}") for step in flow["flow_status"]["modules"] if step.get("job")]
    started_at = next(step["started_at"] for step in steps if step["job_kind"] == "aiagent")
    versions = call(f"resources/history/p/{agent}")["versions"]
    version = max(
        (version for version in versions if version["created_at"] <= started_at), key=lambda version: version["version"]
    )
    return call(f"resources/history/v/{version['id']}")


def call(path: str) -> Any:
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
