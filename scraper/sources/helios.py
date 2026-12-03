"""Helios — public REST API at restapi.helios.pl."""
from datetime import date, datetime, timedelta

from ..http import get
from ..models import Cinema, Movie, Screening

API = "https://restapi.helios.pl/api"

CINEMAS = [
    Cinema("helios-forum", "Helios Forum", "Gdańsk",
           "https://helios.pl/gdansk/kino-helios-forum/repertuar", "Helios"),
    Cinema("helios-metropolia", "Helios Metropolia", "Gdańsk",
           "https://helios.pl/gdansk/kino-helios-metropolia/repertuar", "Helios"),
    Cinema("helios-gdynia", "Helios Riviera", "Gdynia",
           "https://helios.pl/gdynia/kino-helios/repertuar", "Helios"),
]
API_IDS = {
    "helios-forum": "60cfe883-55aa-4e28-be7f-233f589a34cb",
    "helios-metropolia": "d09e2607-693f-479f-8deb-59a18add40eb",
    "helios-gdynia": "0bdb21cd-cf7d-4efb-829f-d1913a666b83",
}


def fetch(days: int = 14) -> tuple[list[Cinema], list[Movie]]:
    movies_raw = {m["id"]: m for m in get(f"{API}/movie").json()}
    movies: dict[str, Movie] = {}
    start = date.today()
    end = start + timedelta(days=days)

    for cinema in CINEMAS:
        screenings = get(
            f"{API}/cinema/{API_IDS[cinema.id]}/screening",
            params={"dateTimeFrom": f"{start}T00:00:00", "dateTimeTo": f"{end}T00:00:00"},
        ).json()
        for s in screenings:
            raw = movies_raw.get(s["movieId"])
            if raw is None:
                continue
            m = movies.get(raw["id"])
            if m is None:
                m = movies[raw["id"]] = Movie(
                    title=raw["title"].strip(),
                    original_title=(raw.get("originalTitle") or "").strip() or None,
                    year=raw.get("yearOfProduction") or None,
                    duration=raw.get("duration") or None,
                    poster=(raw.get("posters") or [None])[0],
                    description=raw.get("shortDescription") or raw.get("description"),
                    genres=[g["name"] for g in raw.get("genres") or []],
                    director=raw.get("director") or None,
                )
            m.screenings.append(Screening(
                cinema_id=cinema.id,
                start=datetime.fromisoformat(s["screeningTimeFrom"]),
                format=s.get("printType") or None,
                lang=s.get("speakingType") or None,
                url=cinema.url,
            ))
    return CINEMAS, list(movies.values())
