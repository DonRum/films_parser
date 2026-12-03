"""Kino Spektrum (Sopot) — server-rendered HTML from systembiletowy.pl."""
import re
from datetime import datetime
from urllib.parse import urljoin
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup

from ..http import get
from ..models import Cinema, Movie, Screening

BASE = "https://bilety.kinospektrum.pl/"
TZ = ZoneInfo("Europe/Warsaw")
CINEMA = Cinema("spektrum", "Kino Spektrum", "Sopot", BASE)


def parse(html: str) -> list[Movie]:
    soup = BeautifulSoup(html, "lxml")
    movies: dict[str, Movie] = {}
    for item in soup.select("div.event-item"):
        date_cls = next((c for c in item["class"] if re.fullmatch(r"\d{4}-\d{2}-\d{2}", c)), None)
        link = item.select_one(".title a")
        date_box = item.select_one(".date")
        if not (date_cls and link and date_box):
            continue
        box_text = date_box.get_text(" ", strip=True)
        tm = re.search(r"godz\.\s*(\d{1,2}):(\d{2})", box_text)
        if not tm:
            continue
        title = link.get_text(strip=True)
        m = movies.get(title)
        if m is None:
            dur = re.search(r"(\d+)\s*''", box_text)
            img = item.select_one("img")
            desc = item.select_one(".description")
            m = movies[title] = Movie(
                title=title,
                duration=int(dur.group(1)) if dur else None,
                poster=urljoin(BASE, img["src"]) if img and img.get("src") else None,
                description=desc.get_text(" ", strip=True) if desc else None,
            )
        y, mo, d = map(int, date_cls.split("-"))
        hall = box_text.rsplit(tm.group(0), 1)[-1].strip() or None
        m.screenings.append(Screening(
            cinema_id=CINEMA.id,
            start=datetime(y, mo, d, int(tm.group(1)), int(tm.group(2)), tzinfo=TZ),
            hall=hall,
            url=urljoin(BASE, link["href"]),
        ))
    return list(movies.values())


def fetch() -> tuple[list[Cinema], list[Movie]]:
    return [CINEMA], parse(get(BASE).text)
