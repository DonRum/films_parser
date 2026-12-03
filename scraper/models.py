"""Common data model shared by all cinema sources."""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field, asdict
from datetime import datetime


@dataclass
class Cinema:
    id: str
    name: str
    city: str
    url: str
    chain: str | None = None


@dataclass
class Screening:
    cinema_id: str
    start: datetime  # timezone-aware (Europe/Warsaw)
    hall: str | None = None
    format: str | None = None  # e.g. "2D", "3D", "IMAX"
    lang: str | None = None  # e.g. "DUB", "NAP" (napisy / subtitles)
    url: str | None = None  # ticket / details link
    note: str | None = None  # e.g. special-event label
    seats_left: int | None = None  # 0 = sold out


@dataclass
class Movie:
    title: str
    original_title: str | None = None
    year: str | None = None
    duration: int | None = None  # minutes
    poster: str | None = None
    description: str | None = None
    genres: list[str] = field(default_factory=list)
    director: str | None = None
    screenings: list[Screening] = field(default_factory=list)
    access: dict | None = None  # Kino Dostępne: ad/lektor/pjm/sdh + app window

    @property
    def key(self) -> str:
        return normalize_title(self.title)


def normalize_title(title: str) -> str:
    """Key used to merge the same film coming from different cinemas."""
    t = unicodedata.normalize("NFKD", title.lower().replace("ł", "l"))
    t = "".join(c for c in t if not unicodedata.combining(c))
    t = re.sub(r"\b(2d|3d|imax|dubbing|napisy|dub|nap)\b", " ", t)
    t = re.sub(r"[^a-z0-9]+", " ", t)
    return t.strip()


def to_jsonable(obj):
    if isinstance(obj, datetime):
        return obj.isoformat()
    if isinstance(obj, list):
        return [to_jsonable(x) for x in obj]
    if isinstance(obj, dict):
        return {k: to_jsonable(v) for k, v in obj.items()}
    if hasattr(obj, "__dataclass_fields__"):
        return to_jsonable(asdict(obj))
    return obj
