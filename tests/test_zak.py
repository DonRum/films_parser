from datetime import date

import pytest

from scraper.sources.zak import parse_schedule_line

TODAY = date(2026, 12, 3)


def days(line, today=TODAY):
    return [(d.month, d.day, d.hour, d.minute) for d in parse_schedule_line(line, today)]


def test_range_same_month():
    assert days("4-6 grudnia o 20:00") == [(12, 4, 20, 0), (12, 5, 20, 0), (12, 6, 20, 0)]


def test_range_spaces_and_en_dash():
    assert days("27 – 29 listopada o 17:30", date(2026, 11, 20)) == [
        (11, 27, 17, 30), (11, 28, 17, 30), (11, 29, 17, 30)]


def test_range_across_months():
    assert days("30 listopada – 3 grudnia o 18:00", date(2026, 11, 25)) == [
        (11, 30, 18, 0), (12, 1, 18, 0), (12, 2, 18, 0), (12, 3, 18, 0)]


def test_single_day():
    assert days("19 grudnia o 20:00") == [(12, 19, 20, 0)]


def test_list_of_days_and_times():
    assert days("5, 7 grudnia o 17:00 i 19:30") == [
        (12, 5, 17, 0), (12, 5, 19, 30), (12, 7, 17, 0), (12, 7, 19, 30)]


def test_year_rollover():
    out = parse_schedule_line("28 grudnia – 2 stycznia o 18:00", TODAY)
    assert [(d.year, d.month, d.day) for d in out][-1] == (2027, 1, 2)
    assert len(out) == 6


@pytest.mark.parametrize("line", ["Sala kinowa", "20 zł - normalne", "KUP BILET", ""])
def test_not_a_schedule(line):
    assert parse_schedule_line(line, TODAY) == []
