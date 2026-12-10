"""Client for NSE's free website APIs (no key). NSE wants browser-like headers and a cookie
from the home page; we warm the session once and re-warm if a call is refused."""
import threading

import requests

BASE = "https://www.nseindia.com"
ARCHIVES = "https://nsearchives.nseindia.com/content/indices"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36",
    "Accept": "application/json,text/plain,*/*",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": BASE + "/",
}

_session: requests.Session | None = None
_lock = threading.Lock()


def _new_session() -> requests.Session:
    s = requests.Session()
    s.headers.update(HEADERS)
    s.get(BASE, timeout=15)
    return s


def get_json(path: str) -> dict:
    global _session
    with _lock:
        if _session is None:
            _session = _new_session()
        s = _session
    r = s.get(f"{BASE}/api/{path}", timeout=20)
    if r.status_code in (401, 403):
        with _lock:
            _session = _new_session()
            s = _session
        r = s.get(f"{BASE}/api/{path}", timeout=20)
    r.raise_for_status()
    return r.json()


def get_archive_csv(name: str) -> str | None:
    """Index constituent list, e.g. name='nifty50' -> ind_nifty50list.csv. None if NSE has no such file."""
    r = requests.get(f"{ARCHIVES}/ind_{name}list.csv", headers=HEADERS, timeout=20)
    if r.status_code != 200 or not r.text.startswith("Company Name"):
        return None
    return r.text


def all_indices() -> list[dict]:
    return get_json("allIndices")["data"]


def market_status() -> dict:
    return get_json("marketStatus")


def pre_open_all() -> list[dict]:
    return get_json("market-data-pre-open?key=ALL").get("data", [])
