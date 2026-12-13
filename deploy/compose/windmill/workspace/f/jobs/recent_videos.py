"""What Tube read from the videos of the last days, as text for an agent."""

import json
import urllib.request
from datetime import UTC, datetime, timedelta
from typing import Any


def main(days: int = 7) -> str:
    """Collect what Tube read from the videos of the last days.

    :param days: how many days back to look.
    :returns: the videos as text, empty when nothing was read.
    """
    with urllib.request.urlopen("http://tube:8000/api/videos?limit=200", timeout=30) as response:
        videos = json.load(response)
    since = datetime.now(UTC) - timedelta(days=days)
    return "\n\n".join(
        describe(video)
        for video in videos
        if datetime.fromisoformat(video["published_at"]) >= since and (video["extraction"] or {}).get("insight")
    )


def describe(video: dict[str, Any]) -> str:
    """Describe one video.

    :param video: the video as Tube's API returns it, with its insight.
    :returns: its title, link, summary, companies and other topics, one per line.
    """
    insight = video["extraction"]["insight"]
    lines = [
        f"Video: {video['title']}",
        f"Creator: {video['creator_name']}, {video['published_at'][:10]}",
        f"Link: https://www.youtube.com/watch?v={video['id']}",
        f"Summary: {insight['summary']}",
    ]
    for company in insight["companies"]:
        risks = "; ".join(risk["text"] for risk in company["risks"]) or "none named"
        lines.append(
            f"- {company['name']}: {company['stance']}, {company['action']}, "
            f"owns it: {company['owns_it']}, paid by the company: {company['paid_by_company']}. "
            f"{company['summary']} Risks: {risks}"
        )
    lines += [f"- Topic {topic['topic']}: {topic['summary']}" for topic in insight["other_topics"]]
    return "\n".join(lines)
