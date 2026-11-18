import pytest

from app.scraper.catalog import guess_language


@pytest.mark.parametrize(
    ("text", "language"),
    [
        ("The Piscine Père-Marquette is undergoing renovations.", "en"),
        ("La piscine est fermée jusqu'à nouvel ordre.", "fr"),
        ("Le bassin principal sera fermé pour des inspections.", "fr"),
        ("Closed for the season.", "en"),
    ],
)
def test_a_quotes_language_is_guessed_from_common_french_words(text: str, language: str):
    assert guess_language(text) == language
