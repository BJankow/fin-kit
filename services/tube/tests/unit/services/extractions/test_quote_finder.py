import pytest

from tube.schemas import TranscriptLine
from tube.services.extractions.quote_finder import QuoteFinder

transcript = [
    TranscriptLine(start_s=953.2, text="a więc 5000 zł trafiło do Synektiku i"),
    TranscriptLine(start_s=955.9, text="5000 do Digital Network. Obie spółki"),
    TranscriptLine(start_s=958.0, text="[muzyka] ..."),
    TranscriptLine(start_s=960.0, text="spadły do całkiem rozsądnej ceny"),
]


@pytest.mark.parametrize(
    ("text", "timestamp_s"),
    [
        ("5000 zł trafiło do Synektiku", 953),
        ("trafiło do Synektiku i 5000 do Digital Network", 953),
        ("Obie spółki", None),
        ("obie SPÓŁKI, muzyka", 955),
        ("spadły do całkiem rozsądnej", 960),
        ("5000 zł trafiło do XTB", None),
        ("trafiło do Synektik", None),
        ("Synektiku", None),
        ("", None),
    ],
    ids=[
        "one line",
        "over two lines",
        "two words",
        "case and commas",
        "later line",
        "invented",
        "half a word",
        "one word",
        "empty",
    ],
)
def test_find(text: str, timestamp_s: int | None) -> None:
    quote = QuoteFinder(transcript).find(text)
    assert (quote.timestamp_s if quote else None) == timestamp_s
