"""Klub Żak (Gdańsk) — HTML calendar; showtimes are free text like
"30 listopada – 3 grudnia o 18:00" on each film's page."""
import re
from datetime import date, datetime, timedelta
from urllib.parse import urljoin
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup

from ..http import get
from ..models import Cinema, Movie, Screening

BASE = "https://klubzak.com.pl"
TZ = ZoneInfo("Europe/Warsaw")
CINEMA = Cinema("zak", "Klub Żak", "Gdańsk", f"{BASE}/pl/kalendarz?category=kino")

MONTHS = {  # genitive forms + 3-letter abbreviations used on the site
    "stycznia": 1, "lutego": 2, "marca": 3, "kwietnia": 4, "maja": 5, "czerwca": 6,
    "lipca": 7, "sierpnia": 8, "września": 9, "października": 10, "listopada": 11, "grudnia": 12,
    "sty": 1, "lut": 2, "mar": 3, "kwi": 4, "maj": 5, "cze": 6,
    "lip": 7, "sie": 8, "wrz": 9, "paź": 10, "lis": 11, "gru": 12,
}
TIME = r"\d{1,2}[:.]\d{2}"
LINE_RE = re.compile(rf"^(?P<dates>.*?\d.*?)\s+(?:o|godz\.?)\s+(?P<times>{TIME}(?:\s*(?:,|i|oraz|/)\s*{TIME})*)\s*$")


def _year_for(month: int, today: date) -> int:
    # Repertoire looks a few weeks ahead: a month far "behind" today means next year.
    return today.year + 1 if month < today.month - 3 else today.year


def parse_schedule_line(line: str, today: date) -> list[datetime]:
    """'4-6 grudnia o 20:00' -> [datetimes]. Returns [] if the line isn't a schedule."""
    m = LINE_RE.match(line.strip().lower())
    if not m:
        return []
    times = [tuple(map(int, re.split(r"[:.]", t))) for t in re.findall(TIME, m["times"])]

    # Tokenize the date part into points (day, month) and range markers.
    points: list[list] = []  # [day, month or None, is_range_end]
    range_next = False
    for tok in re.findall(r"\d{1,2}|[a-ząćęłńóśźż]+|[-–—]", m["dates"]):
        if tok.isdigit():
            points.append([int(tok), None, range_next])
            range_next = False
        elif tok in "-–—":
            range_next = True
        elif tok in MONTHS:
            for p in points:
                if p[1] is None:
                    p[1] = MONTHS[tok]
    if not points or any(p[1] is None for p in points):
        return []

    days: list[date] = []
    for i, (d, mo, is_end) in enumerate(points):
        cur = date(_year_for(mo, today), mo, d)
        if is_end and days:
            start = days[-1]
            while start < cur:
                start += timedelta(days=1)
                days.append(start)
        else:
            days.append(cur)
    return [datetime(d.year, d.month, d.day, h, mi, tzinfo=TZ) for d in days for h, mi in times]


def parse_film_page(html: str, url: str, today: date) -> Movie | None:
    soup = BeautifulSoup(html, "lxml")
    for t in soup(["script", "style", "nav", "header", "footer"]):
        t.decompose()
    title_el = soup.select_one("h1") or soup.select_one("h2")
    text = soup.get_text("\n", strip=True)
    body = text.split("\nO filmie", 1)[0]

    starts: list[datetime] = []
    for line in body.split("\n"):
        starts += parse_schedule_line(line, today)

    if not starts:  # one-off event: header "05 Gru 11:00"
        hdr = soup.select_one(".date-info")
        if hdr and "Od" not in hdr.get_text():
            parts = hdr.get_text(" ", strip=True).lower().split()
            tm = re.search(TIME, body)
            if len(parts) >= 2 and parts[0].isdigit() and parts[1] in MONTHS and tm:
                mo = MONTHS[parts[1]]
                h, mi = map(int, re.split(r"[:.]", tm.group(0)))
                starts = [datetime(_year_for(mo, today), mo, int(parts[0]), h, mi, tzinfo=TZ)]
    if not starts:
        return None

    hall = None
    hm = re.search(r"\nMiejsce\n(.+)", body)
    if hm:
        hall = hm.group(1).strip()

    title = title_el.get_text(strip=True) if title_el else url
    return Movie(
        title=title,
        screenings=[Screening(CINEMA.id, s, hall=hall, url=url) for s in sorted(set(starts))],
    )


def parse_badge(movie: Movie, badge: str) -> None:
    """'[Original title - ]Director - Countries - Year - NN min.'"""
    parts = [p.strip() for p in re.split(r"\s+[-–]\s+", badge.strip())]
    if len(parts) < 4 or not re.search(r"\d+\s*(min|’|')", parts[-1]) \
            or not re.fullmatch(r"(19|20)\d{2}", parts[-2]):
        if dur := re.search(r"(\d+)\s*(?:min|’|')", badge):
            movie.duration = int(dur.group(1))
        return
    movie.duration = int(re.match(r"\d+", parts[-1]).group(0))
    movie.year = parts[-2]
    head = parts[:-3]  # before countries
    if len(head) >= 2:
        movie.original_title = head[0]
    if head:
        movie.director = re.sub(r"^reż\.\s*", "", head[-1])


def fetch(days: int = 21) -> tuple[list[Cinema], list[Movie]]:
    today = date.today()
    cards: dict[str, dict] = {}
    for i in range(days):
        day = today + timedelta(days=i)
        html = get(f"{BASE}/pl/kalendarz", params={"date": str(day), "category": "kino"}).text
        for a in BeautifulSoup(html, "lxml").select("a.box[href]"):
            img = a.select_one("img")
            badge = a.select_one(".badge")
            cards.setdefault(urljoin(BASE, a["href"]), {
                "poster": urljoin(BASE, img["src"]) if img and img.get("src") else None,
                "badge": badge.get_text(" ", strip=True) if badge else "",
            })

    movies = []
    now = datetime.now(TZ)
    for url, card in cards.items():
        m = parse_film_page(get(url).text, url, today)
        if not m:
            continue
        m.poster = card["poster"]
        parse_badge(m, card["badge"])
        m.screenings = [s for s in m.screenings if s.start >= now.replace(hour=0, minute=0)]
        if m.screenings:
            movies.append(m)
    return [CINEMA], movies
