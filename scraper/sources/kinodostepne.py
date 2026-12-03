"""Kino Dostępne — films with audio description / audio subtitles in the
Kino Dostępne 2.0 app. The public 'Biblioteka' page embeds the whole catalogue
as JSON in its Next.js payload.

Not a cinema: run.py uses it to tag films that are already in the schedule."""
import json
import re
from dataclasses import dataclass
from datetime import datetime

from ..http import get
from ..models import Movie, normalize_title

URL = "https://kinodostepne.pl/biblioteka/"


@dataclass
class AccessibleFilm:
    title: str
    year: int | None
    ad: bool  # audiodeskrypcja
    lektor: bool  # napisy w wersji audio (lektor czyta napisy)
    pjm: bool  # tłumaczenie na polski język migowy
    sdh: bool  # napisy dla niesłyszących
    sdh_label: str | None
    app_from: datetime | None  # window when the track is in the app
    app_to: datetime | None


def _dt(s: str | None) -> datetime | None:
    return datetime.fromisoformat(s.replace("Z", "+00:00")) if s else None


def parse(html: str) -> list[AccessibleFilm]:
    chunks = re.findall(r'self\.__next_f\.push\(\[1,"((?:[^"\\]|\\.)*)"\]\)', html)
    payload = "".join(json.loads(f'"{c}"') for c in chunks)
    dec = json.JSONDecoder()
    films: list[dict] = []
    for m in re.finditer(r'\[\{"id":\d+,"CRM_ID"', payload):
        arr, _ = dec.raw_decode(payload, m.start())
        if len(arr) > len(films):
            films = arr
    if not films:
        raise ValueError("film catalogue not found in page payload (site layout changed?)")
    return [
        AccessibleFilm(
            title=f["name"].strip(),
            year=f.get("year_of_production"),
            ad=bool(f.get("has_ad")), lektor=bool(f.get("has_l")),
            pjm=bool(f.get("has_pjm")), sdh=bool(f.get("has_sdh")),
            sdh_label=f.get("has_sdh_label"),
            app_from=_dt(f.get("visible_start_on")), app_to=_dt(f.get("visible_end_on")),
        )
        for f in films
        if f.get("publish", True)
    ]


def fetch() -> list[AccessibleFilm]:
    return parse(get(URL).text)


def _split_year(title: str, year) -> tuple[str, int | None]:
    """'Lalka (1968)' -> ('Lalka', 1968)"""
    m = re.match(r"^(.*?)\s*\((\d{4})\)\s*$", title)
    return (m[1], int(m[2])) if m else (title, year)


def _keys(m: Movie) -> list[str]:
    """Ways a scheduled film may be written vs. the catalogue."""
    keys = [m.key, normalize_title(m.original_title or "")]
    if ":" in m.title:  # "Kino na kozetce: Powiedz mi, co czujesz"
        keys.append(normalize_title(m.title.rpartition(":")[2]))
    keys.append(normalize_title(re.sub(r"\([^)]*\)", " ", m.title)))  # "Tierra viva (PL/ENG)"
    return [k for k in dict.fromkeys(keys) if k]


def _years_match(a, b) -> bool:
    try:
        return abs(int(a) - int(b)) <= 1  # cinemas and the catalogue often differ by a year
    except (TypeError, ValueError):
        return True  # unknown year on either side: trust the title


def tag(movies: list[Movie], catalogue: list[AccessibleFilm]) -> int:
    """Attach `access` info to movies found in the catalogue. Returns how many matched.
    Only films with an app window count: the rest are archive tracks a cinema must order."""
    by_title: dict[str, list[AccessibleFilm]] = {}
    for f in catalogue:
        if f.app_from and f.app_to and (f.ad or f.lektor):
            title, f.year = _split_year(f.title, f.year)
            by_title.setdefault(normalize_title(title), []).append(f)
    n = 0
    for m in movies:
        cands = [f for k in _keys(m) for f in by_title.get(k, [])]
        hit = next((f for f in cands if _years_match(f.year, m.year)), None)
        if hit:
            m.access = {
                "ad": hit.ad, "lektor": hit.lektor, "pjm": hit.pjm, "sdh": hit.sdh,
                "sdh_label": hit.sdh_label,
                "from": hit.app_from.isoformat(), "to": hit.app_to.isoformat(),
            }
            n += 1
    return n
