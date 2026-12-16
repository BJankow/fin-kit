import re


def respell(text: str, spellings: dict[str, str]) -> str:
    """Show a text with misspelled company names replaced by their listing's name.

    :param text: as the reader wrote it.
    :param spellings: misspelling to the name to show.
    :returns: the text to show.
    """
    # longest first, so "Synectis S.A." goes whole before "Synectis" could split it
    for spelling in sorted(spellings, key=len, reverse=True):
        text = re.sub(rf"(?<!\w){re.escape(spelling)}(?!\w)", spellings[spelling], text, flags=re.IGNORECASE)
    return text
