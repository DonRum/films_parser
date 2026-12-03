"""Run all sources, merge films by title, write data/movies.json.

A failing source never kills the whole run: its error goes into the
output's "errors" list and the rest still publishes.
"""
import json
import sys
import traceback
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from .models import Movie, normalize_title, to_jsonable
from .sources import helios, kameralne, spektrum, zak

SOURCES = {"helios": helios, "spektrum": spektrum, "zak": zak, "kameralne": kameralne}
TZ = ZoneInfo("Europe/Warsaw")


def merge(movies: list[Movie]) -> list[Movie]:
    by_key: dict[str, Movie] = {}
    # Special events ("Seans przyjazny sensorycznie: Pikkuli…") go last so they
    # can attach to the plain film when the part after ':' matches it.
    for m in sorted(movies, key=lambda m: ":" in m.title):
        cur = by_key.get(m.key)
        if cur is None and ":" in m.title:
            label, _, rest = m.title.rpartition(":")
            cur = by_key.get(normalize_title(rest))
            if cur is not None:
                for s in m.screenings:
                    s.note = label.strip()
        if cur is None:
            by_key[m.key] = m
            continue
        cur.screenings += m.screenings
        for f in ("original_title", "year", "duration", "poster", "description", "director"):
            if not getattr(cur, f) and getattr(m, f):
                setattr(cur, f, getattr(m, f))
        cur.genres = cur.genres or m.genres
    for m in by_key.values():
        m.screenings.sort(key=lambda s: s.start)
    return sorted(by_key.values(), key=lambda m: m.screenings[0].start)


def main(out: str = "data/movies.json") -> int:
    cinemas, movies, errors = [], [], []
    for name, src in SOURCES.items():
        try:
            c, m = src.fetch()
            cinemas += c
            movies += m
            print(f"{name}: {len(m)} films, {sum(len(x.screenings) for x in m)} screenings")
        except Exception as e:  # noqa: BLE001 — keep other sources alive
            traceback.print_exc()
            errors.append({"source": name, "error": f"{type(e).__name__}: {e}"})

    now = datetime.now(TZ)
    for m in movies:
        m.screenings = [s for s in m.screenings if s.start >= now - timedelta(minutes=30)]
    movies = merge([m for m in movies if m.screenings])

    data = {
        "updated": now.isoformat(timespec="seconds"),
        "cinemas": cinemas,
        "movies": [{"key": m.key, **to_jsonable(m)} for m in movies],
        "errors": errors,
    }
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    Path(out).write_text(json.dumps(to_jsonable(data), ensure_ascii=False, indent=1))
    print(f"wrote {out}: {len(movies)} films, errors: {errors or 'none'}")
    # Fail the run only if *everything* failed, so a broken site doesn't wipe data.
    return 1 if len(errors) == len(SOURCES) else 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
