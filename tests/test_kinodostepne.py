import json
from datetime import datetime, timezone

from scraper.models import Movie
from scraper.sources.kinodostepne import parse, tag


def film(name, year, ad=True, l=False, start="2026-06-01T00:00:00.000000Z", end="2027-12-30T23:00:00.000000Z", **kw):
    return {"id": 1, "CRM_ID": "x", "name": name, "year_of_production": year, "has_ad": ad, "has_l": l,
            "has_pjm": False, "has_sdh": False, "has_sdh_label": None, "publish": True,
            "visible_start_on": start, "visible_end_on": end, **kw}


def page(films):
    # Mimic Next.js: payload is a JS string literal split across push() calls.
    payload = '5:["$","div",null,{"movies":' + json.dumps(films, ensure_ascii=False, separators=(",", ":")) + "}]"
    half = len(payload) // 2
    return "".join(f'<script>self.__next_f.push([1,{json.dumps(p)}])</script>' for p in (payload[:half], payload[half:]))


def test_parse_reads_flags_and_window():
    [f] = parse(page([film("Pieśni lasu", 2025, l=True)]))
    assert (f.title, f.ad, f.lektor) == ("Pieśni lasu", True, True)
    assert f.app_from == datetime(2026, 6, 1, tzinfo=timezone.utc)


def test_tag_matches_with_year_tolerance_and_title_variants():
    cat = parse(page([
        film("Ojczyzna", 2025, l=True),
        film("Lalka (1968)", 1968), film("Lalka (2026)", 2026, l=True),
        film("Powiedz mi, co czujesz", 2026),
        film("Archiwalny", 2020, start=None, end=None),  # not in the app: never tagged
    ]))
    ms = [Movie("Ojczyzna", year="2026"), Movie("Lalka", year="2026"),
          Movie("KINO NA KOZETCE: Powiedz mi, co czujesz"), Movie("Archiwalny", year="2020")]
    assert tag(ms, cat) == 3
    assert ms[0].access["lektor"] is True
    assert ms[1].access["lektor"] is True  # the 2026 version, not 1968
    assert ms[2].access["ad"] is True
    assert ms[3].access is None
