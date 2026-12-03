import json
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from scraper import run
from scraper.models import Movie

NOW = datetime(2026, 12, 3, 12, 0, tzinfo=ZoneInfo("Europe/Warsaw"))
ACCESS = {"ad": True, "lektor": True, "pjm": False, "sdh": False, "sdh_label": None,
          "from": "2026-06-02T22:00:00+00:00", "to": "2027-12-30T23:00:00+00:00"}


def boom():
    raise ConnectionError("kinodostepne.pl down")


@pytest.fixture
def prev_file(tmp_path, monkeypatch):
    prev = {"access_updated": "2026-12-02T09:00:00+01:00", "movies": [
        {"key": "ojczyzna", "title": "Ojczyzna", "original_title": "Fatherland", "year": "2026", "access": ACCESS},
        {"key": "inny", "title": "Inny", "access": None},
    ]}
    f = tmp_path / "movies.json"
    f.write_text(json.dumps(prev))
    monkeypatch.setenv("PREVIOUS_DATA", str(f))
    monkeypatch.setattr(run.kinodostepne, "fetch", boom)
    return f


def test_fallback_reuses_previous_tags_and_keeps_old_date(prev_file):
    movies, errors = [Movie("Ojczyzna", year="2026"), Movie("Inny")], []
    updated, stale = run.tag_access(movies, NOW, errors)
    assert stale is True and updated == "2026-12-02T09:00:00+01:00"
    assert movies[0].access == ACCESS and movies[1].access is None
    assert errors[0]["source"] == "kinodostepne"


def test_fallback_matches_renamed_film_by_original_title(prev_file):
    movies = [Movie("Ojczyzna (napisy PL)", original_title="Fatherland", year="2026")]
    run.tag_access(movies, NOW, [])
    assert movies[0].access == ACCESS


def test_no_previous_data_means_no_tags_but_stale_flag(monkeypatch):
    monkeypatch.delenv("PREVIOUS_DATA", raising=False)
    monkeypatch.setattr(run.kinodostepne, "fetch", boom)
    movies = [Movie("Ojczyzna")]
    assert run.tag_access(movies, NOW, []) == (None, True)
    assert movies[0].access is None


def test_success_is_fresh(monkeypatch):
    monkeypatch.setattr(run.kinodostepne, "fetch", lambda: [])
    assert run.tag_access([], NOW, []) == (NOW.isoformat(timespec="seconds"), False)
