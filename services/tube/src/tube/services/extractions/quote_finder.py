import re
from bisect import bisect_right

from tube.schemas import Quote, TranscriptLine


class QuoteFinder:
    """Finds quotes in one transcript. Ignores case, punctuation and line breaks, but no word."""

    _min_words = 3  # a one-word quote is found anywhere and proves nothing

    def __init__(self, transcript: list[TranscriptLine]) -> None:
        """Prepare a transcript for searching.

        :param transcript: caption lines in order.
        """
        self._starts: list[int] = []
        self._seconds: list[int] = []
        text = " "
        for line in transcript:
            words = self._simplify(line.text)
            if words:
                self._starts.append(len(text))
                self._seconds.append(int(line.start_s))
                text += words + " "
        self._text = text

    def find(self, text: str) -> Quote | None:
        """Find a quote.

        :param text: the quote as the LLM gave it.
        :returns: the quote with its timestamp, or None when it is not in the transcript.
        """
        words = self._simplify(text)
        if words.count(" ") + 1 < self._min_words:
            return None
        position = self._text.find(f" {words} ")
        if position < 0:
            return None
        return Quote(text=text, timestamp_s=self._seconds[bisect_right(self._starts, position + 1) - 1])

    @staticmethod
    def _simplify(text: str) -> str:
        return " ".join(re.findall(r"\w+", text.casefold()))
