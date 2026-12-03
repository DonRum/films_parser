import pytest

from scraper.sources.kameralne import split_title


@pytest.mark.parametrize("raw,expected", [
    ("Gradiva (2D/napisy)", ("Gradiva", None, "2D", "NAP")),
    ("Sekrety i kłamstwa (1996)(2D/napisy)", ("Sekrety i kłamstwa", "1996", "2D", "NAP")),
    ("Wiedźmin (2001) (2D/oryginalny)", ("Wiedźmin", "2001", "2D", "ORG")),
    ("FilmQuiz w Kameralnym", ("FilmQuiz w Kameralnym", None, None, None)),
    ("2001: Odyseja kosmiczna (2D/napisy)", ("2001: Odyseja kosmiczna", None, "2D", "NAP")),
])
def test_split_title(raw, expected):
    assert split_title(raw) == expected
