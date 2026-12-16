from typing import Any

# what YoutubeClient needs of yt-dlp: the Videos tab listed lazily, page by page, without opening
# each video. English, because only English "3 weeks ago" becomes a date; the exact date and the
# original title come from each video's own page.
YOUTUBE_DL_OPTIONS: dict[str, Any] = {
    "extract_flat": "in_playlist",
    "lazy_playlist": True,
    "quiet": True,
    "no_warnings": True,
    "extractor_args": {"youtubetab": {"approximate_date": [""]}},
}
