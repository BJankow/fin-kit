import difflib

from tube.repositories.company_profiles import CompanyProfileRecord
from tube.schemas import Company

# words that say what kind of company it is, not which one; trailing ones are dropped from a listing's name
_LEGAL_WORDS = {
    "&", "ab", "ag", "akcyjna", "asa", "co", "co.", "company", "corp", "corp.", "corporation", "group", "holding",
    "holdings", "inc", "inc.", "limited", "ltd", "ltd.", "n.v.", "nv", "oyj", "plc", "s.a.", "sa", "se", "spolka",
    "spółka", "spólka",
}  # fmt: skip
# "Synex" for Synektik scores 0.62; an abbreviation such as PZU for Powszechny Zakład stays far below
_SIMILAR_ENOUGH = 0.6


def build_spelling_map(listings: dict[str, CompanyProfileRecord], companies: list[Company]) -> dict[str, str]:
    """Map each misspelling readers wrote of a confirmed company to the name its listing gives it.

    :param listings: the listing that confirmed each company, by company key.
    :param companies: the companies as readers wrote them.
    :returns: spelling to the listing's short name; abbreviations and spellings the name already contains are left
        out, since they are not misspellings.
    """
    spelling_map = {}
    for company in companies:
        listing = listings.get(company.key)
        if listing is None or not listing.name:
            continue
        short_name = _short_name(listing.name)
        for said in filter(None, {company.name, company.name_as_heard}):
            # compared without legal words, which say nothing of the spelling; replaced with and without them
            base = _short_name(said)
            folded, short_folded = base.casefold(), short_name.casefold()
            if (
                folded not in short_folded
                and difflib.SequenceMatcher(None, folded, short_folded).ratio() >= _SIMILAR_ENOUGH
            ):
                spelling_map[said] = short_name
                spelling_map[base] = short_name
    return spelling_map


def _short_name(name: str) -> str:
    words = name.split()
    while len(words) > 1 and words[-1].casefold().strip(",") in _LEGAL_WORDS:
        words.pop()
    return " ".join(words).strip(",")
