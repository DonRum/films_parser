"""Cinemas we can't read directly (Multikino is behind a Cloudflare bot check),
taken from Filmweb's public repertoire pages. One page = one cinema, one day.
Showtime links point straight to the cinema's own ticket page."""
import re
from datetime import date, datetime, timedelta
from urllib.parse import urljoin
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup

from ..http import get
from ..models import Cinema, Movie, Screening

BASE = "https://www.filmweb.pl"
TZ = ZoneInfo("Europe/Warsaw")

# (Cinema, Filmweb path)
CINEMAS = [
    (Cinema("multikino-gdansk", "Multikino", "Gdańsk",
            "https://www.multikino.pl/repertuar/gdansk", "Multikino"),
     "/showtimes/Gda%C5%84sk/Multikino-218"),
]
LANGS = {"dubbing": "DUB", "subtitles": "NAP", "lector": "LEK", "original": "ORG", "polish": None}
FORMATS = {"2d": "2D", "3d": "3D", "imax": "IMAX", "4dx": "4DX", "screenx": "ScreenX", "vip": "VIP"}


def _duration(txt: str) -> int | None:
    m = re.match(r"(?:(\d+)h)?\s*(?:(\d+)m)?", txt.strip())
    return int(m[1] or 0) * 60 + int(m[2] or 0) if m and (m[1] or m[2]) else None


def parse(html: str, cinema: Cinema) -> list[Movie]:
    soup = BeautifulSoup(html, "lxml")
    out = []
    for item in soup.select(".showtimesFilmsItem"):
        title_el = item.select_one(".preview__title")
        tiles = item.select(".seanceTile[data-date][data-value]")
        if not (title_el and tiles):
            continue
        sel = lambda c: (e.get_text(" ", strip=True) if (e := item.select_one(c)) else None)  # noqa: E731
        img = item.select_one("img.poster__image")
        movie = Movie(
            title=title_el.get_text(" ", strip=True),
            original_title=sel(".preview__alternateTitle"),
            year=sel(".preview__year"),
            duration=_duration(sel(".preview__duration") or ""),
            poster=img.get("src") if img else None,
            description=sel(".preview__plotText"),
            genres=[g.get_text(strip=True) for g in item.select(".preview__genresInHeader span")],
            director=", ".join(a.get_text(strip=True) for a in item.select(".preview__detail--director [itemprop=name]")) or None,
        )
        for t in tiles:
            h, mi = map(int, t["data-value"].split(":"))
            y, mo, d = map(int, t["data-date"].split("-"))
            link = t.select_one("a.seanceTile__link[href]")
            ftype = (t.get("data-type") or "").lower()
            movie.screenings.append(Screening(
                cinema_id=cinema.id,
                start=datetime(y, mo, d, h, mi, tzinfo=TZ),
                format=FORMATS.get(ftype, ftype.upper() or None) if ftype != "globals" else None,
                lang=LANGS.get(t.get("data-lang"), t.get("data-lang")),
                url=urljoin(BASE, link["href"]) if link else cinema.url,
            ))
        out.append(movie)
    return out


def fetch(days: int = 14) -> tuple[list[Cinema], list[Movie]]:
    movies: dict[str, Movie] = {}
    for cinema, path in CINEMAS:
        empty_streak = 0
        for day in range(days):
            day_movies = parse(get(BASE + path, params={"day": day} if day else None, delay=1.0).text, cinema)
            empty_streak = 0 if day_movies else empty_streak + 1
            if empty_streak >= 3:  # repertoire not published further ahead
                break
            for m in day_movies:
                key = f"{cinema.id}:{m.title}"
                if key in movies:
                    movies[key].screenings += m.screenings
                else:
                    movies[key] = m
    return [c for c, _ in CINEMAS], list(movies.values())
