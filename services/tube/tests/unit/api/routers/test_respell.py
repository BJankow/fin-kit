from tube.api.routers.pages.respell import respell


def test_a_misspelling_is_replaced_as_a_whole_word_in_any_case() -> None:
    spellings = {"Synectic": "Synektik", "Synectis S.A.": "Synektik"}
    text = "Bought synectic and Synectis S.A., kept Synectics."
    assert respell(text, spellings) == "Bought Synektik and Synektik, kept Synectics."
