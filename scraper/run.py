"""Run all sources, merge films by title, write data/movies.json.

A failing source never kills the whole run: its error goes into the
output's "errors" list and the rest still publishes.
"""
import json
import os
import sys
import traceback
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from .models import Movie, normalize_title, to_jsonable
from .sources import filmweb, helios, kameralne, kinodostepne, spektrum, zak

SOURCES = {"helios": helios, "spektrum": spektrum, "zak": zak, "kameralne": kameralne, "multikino": filmweb}
TZ = ZoneInfo("Europe/Warsaw")


def merge(movies: list[Movie]) -> list[Movie]:
    by_key: dict[str, Movie] = {}
    by_orig: dict[str, Movie] = {}  # "original title|year" — catches different Polish titles

    def orig_key(m: Movie) -> str | None:
        return f"{normalize_title(m.original_title)}|{m.year}" if m.original_title and m.year else None

    # Special events ("Seans przyjazny sensorycznie: Pikkuli…") go last so they
    # can attach to the plain film when the part after ':' matches it.
    for m in sorted(movies, key=lambda m: ":" in m.title):
        cur = by_key.get(m.key) or by_orig.get(orig_key(m))
        if cur is not None and cur.key != m.key:
            by_key.setdefault(m.key, cur)
        if cur is None and ":" in m.title:
            label, _, rest = m.title.rpartition(":")
            cur = by_key.get(normalize_title(rest))
            if cur is not None:
                for s in m.screenings:
                    s.note = label.strip()
        if cur is None:
            by_key[m.key] = m
            if ok := orig_key(m):
                by_orig.setdefault(ok, m)
            continue
        if ok := orig_key(m):
            by_orig.setdefault(ok, cur)
        cur.screenings += m.screenings
        for f in ("original_title", "year", "duration", "poster", "description", "director"):
            if not getattr(cur, f) and getattr(m, f):
                setattr(cur, f, getattr(m, f))
        cur.genres = cur.genres or m.genres
    unique = list({id(m): m for m in by_key.values()}.values())  # aliases point to the same film
    for m in unique:
        m.screenings.sort(key=lambda s: s.start)
    return sorted(unique, key=lambda m: m.screenings[0].start)


def load_previous(src: str | None) -> dict | None:
    """Previously published movies.json (URL or local path), or None."""
    if not src:
        return None
    try:
        if src.startswith(("http://", "https://")):
            from .http import get
            return get(src, retries=2).json()
        return json.loads(Path(src).read_text())
    except Exception as e:  # noqa: BLE001
        print(f"previous data unavailable ({src}): {type(e).__name__}: {e}")
        return None


def tag_access(movies: list[Movie], now: datetime, errors: list) -> tuple[str | None, bool]:
    """Tag films from Kino Dostępne. If its site fails, keep the last published tags
    rather than silently dropping every badge. Returns (access_updated, stale)."""
    try:
        n = kinodostepne.tag(movies, kinodostepne.fetch())
        print(f"kinodostepne: {n} films tagged")
        return now.isoformat(timespec="seconds"), False
    except Exception as e:  # noqa: BLE001 — a failure here must not block the schedule
        traceback.print_exc()
        errors.append({"source": "kinodostepne", "error": f"{type(e).__name__}: {e}"})

    prev = load_previous(os.environ.get("PREVIOUS_DATA"))
    if not prev:
        return None, True
    by_key, by_orig = {}, {}
    for pm in prev.get("movies", []):
        if pm.get("access"):
            by_key[pm["key"]] = pm["access"]
            if pm.get("original_title") and pm.get("year"):
                by_orig[f"{normalize_title(pm['original_title'])}|{pm['year']}"] = pm["access"]
    n = 0
    for m in movies:
        a = by_key.get(m.key) or by_orig.get(f"{normalize_title(m.original_title or '')}|{m.year}")
        if a:
            m.access, n = a, n + 1
    print(f"kinodostepne: reused {n} tags from previous publish ({prev.get('access_updated')})")
    # Keep the date of the last *real* fetch, so the app can say how old the tags are.
    return prev.get("access_updated"), True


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
    start_of_today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    for m in movies:
        # Keep the whole of today: the app hides past ones itself (with a "show past" switch).
        m.screenings = [s for s in m.screenings if s.start >= start_of_today]
    movies = merge([m for m in movies if m.screenings])

    access_updated, access_stale = tag_access(movies, now, errors)

    data = {
        "updated": now.isoformat(timespec="seconds"),
        "cinemas": cinemas,
        "movies": [{"key": m.key, **to_jsonable(m)} for m in movies],
        "errors": errors,
        "access_updated": access_updated,  # when Kino Dostępne data was last fetched OK
        "access_stale": access_stale,  # True = tags copied from the previous publish
    }
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    Path(out).write_text(json.dumps(to_jsonable(data), ensure_ascii=False, indent=1))
    print(f"wrote {out}: {len(movies)} films, errors: {errors or 'none'}")
    # Fail the run only if *everything* failed, so a broken site doesn't wipe data.
    return 1 if len(errors) == len(SOURCES) else 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
