import time

import requests

UA = "Mozilla/5.0 (compatible; KinoTrojmiasto/0.1; personal repertoire aggregator)"

_session = requests.Session()
_session.headers.update({"User-Agent": UA, "Accept-Language": "pl,en;q=0.8"})


def get(url: str, *, params=None, retries: int = 3, delay: float = 0.5) -> requests.Response:
    """GET with small retry/backoff; politely spaced to not hammer small sites."""
    last = None
    for attempt in range(retries):
        try:
            r = _session.get(url, params=params, timeout=30)
            r.raise_for_status()
            if "charset" not in r.headers.get("Content-Type", "").lower():
                r.encoding = "utf-8"  # otherwise requests assumes Latin-1 and mangles "ś" etc.
            time.sleep(delay)
            return r
        except requests.RequestException as e:
            last = e
            time.sleep(2 ** attempt)
    raise last
