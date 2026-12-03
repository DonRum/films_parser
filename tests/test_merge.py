from datetime import datetime
from zoneinfo import ZoneInfo

from scraper.models import Movie, Screening
from scraper.run import merge

TZ = ZoneInfo("Europe/Warsaw")


def mv(title, cinema, hour, **kw):
    return Movie(title=title, screenings=[Screening(cinema, datetime(2026, 12, 3, hour, tzinfo=TZ))], **kw)


def test_same_title_different_diacritics_merge():
    out = merge([mv("Pieśni lasu", "a", 10), mv("Piesni Lasu", "b", 12)])
    assert len(out) == 1 and len(out[0].screenings) == 2


def test_different_polish_titles_same_original_merge():
    out = merge([
        mv("Spider-Man. (Całkiem nowy) Całkiem nowy dzień", "helios", 10, original_title="Spider-Man: Brand New Day", year="2026"),
        mv("Spider-Man: Całkiem nowy dzień", "multikino", 12, original_title="Spider-Man: Brand New Day", year="2026"),
    ])
    assert len(out) == 1 and {s.cinema_id for s in out[0].screenings} == {"helios", "multikino"}


def test_remake_with_same_original_but_other_year_stays_separate():
    out = merge([mv("Diuna", "a", 10, original_title="Dune", year="2021"),
                 mv("Diuna (1984)", "b", 12, original_title="Dune", year="1984")])
    assert len(out) == 2


def test_special_event_attaches_with_note():
    out = merge([mv("Pikkuli i świąteczny Renifer", "a", 10),
                 mv("Seans przyjazny sensorycznie: Pikkuli i Świąteczny Renifer", "zak", 11)])
    assert len(out) == 1
    assert [s.note for s in out[0].screenings] == [None, "Seans przyjazny sensorycznie"]
