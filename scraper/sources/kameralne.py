"""Kino Kameralne Cafe (Gdańsk) — repertoire lives in the biletyna.pl embed widget."""
import re
from datetime import date, datetime, timedelta
from urllib.parse import urljoin
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup

from ..http import get
from ..models import Cinema, Movie, Screening

IFID = 226
BASE = f"https://iframe{IFID}.biletyna.pl"
TZ = ZoneInfo("Europe/Warsaw")
CINEMA = Cinema("kameralne", "Kino Kameralne Cafe", "Gdańsk", "https://www.kinokameralnecafe.pl/repertuar/")

LANGS = {"napisy": "NAP", "dubbing": "DUB", "oryginalny": "ORG", "oryginał": "ORG", "lektor": "LEK"}
# "Sekrety i kłamstwa (1996)(2D/napisy)" -> title, year, format, lang
TITLE_RE = re.compile(r"^(?P<title>.*?)\s*(?:\((?P<year>(?:19|20)\d{2})\))?\s*(?:\((?P<fmt>[^/()]+)/(?P<lang>[^()]+)\))?\s*$")


def split_title(raw: str) -> tuple[str, str | None, str | None, str | None]:
    m = TITLE_RE.match(raw.strip())
    lang = (m["lang"] or "").strip().lower()
    return m["title"].strip(), m["year"], (m["fmt"] or "").strip() or None, LANGS.get(lang, lang or None)


def parse(html: str) -> list[tuple[Movie, Screening]]:
    out = []
    soup = BeautifulSoup(html, "lxml")
    for ev in soup.select("div.iframe_all"):
        dt = re.search(r"(\d{2})\.(\d{2})\.(\d{4})\D+(\d{1,2}):(\d{2})", ev.select_one(".event-date").get_text(" ", strip=True)) \
            if ev.select_one(".event-date") else None
        link = ev.select_one(".iframe_all_event_title a")
        if not (dt and link):
            continue
        d, mo, y, h, mi = map(int, dt.groups())
        title, year, fmt, lang = split_title(link.get_text(" ", strip=True))
        sub = ev.select_one(".iframe_all_event_title p.B-font-weight--light")
        img = ev.select_one(".B-event__poster img")
        seats = ev.select_one(".event-free-places strong")
        buy = ev.select_one("a.B-btn[href]")
        movie = Movie(
            title=title, year=year,
            poster=urljoin(BASE, img["src"]) if img and img.get("src") else None,
            description=sub.get_text(" ", strip=True) or None if sub else None,
        )
        scr = Screening(
            cinema_id=CINEMA.id,
            start=datetime(y, mo, d, h, mi, tzinfo=TZ),
            format=fmt, lang=lang,
            url=urljoin(BASE, buy["href"]) if buy else CINEMA.url,
            seats_left=int(seats.get_text(strip=True)) if seats else 0,
        )
        out.append((movie, scr))
    return out


def fetch(days: int = 21, max_pages: int = 8) -> tuple[list[Cinema], list[Movie]]:
    horizon = datetime.combine(date.today() + timedelta(days=days), datetime.min.time(), TZ)
    movies: dict[str, Movie] = {}
    seen = set()
    for page in range(1, max_pages + 1):
        rows = parse(get(f"{BASE}/if/index/", params={"display": "all", "ifid": IFID, "page": page}).text)
        new = [(m, s) for m, s in rows if s.url not in seen]
        if not new:
            break
        for m, s in new:
            seen.add(s.url)
            cur = movies.setdefault(m.title, m)
            cur.screenings.append(s)
        if max(s.start for _, s in new) > horizon:
            break
    return [CINEMA], list(movies.values())
