"""Which stocks we track and which index / sector each belongs to.

Source: NSE's published constituent CSVs (nsearchives). Cached on disk once per day."""
import csv
import io
import json
import threading
from pathlib import Path

from . import clock, nse

CACHE_DIR = Path(__file__).resolve().parent.parent / "data" / "cache"

# Size buckets, checked in this order -> the stock's "INDEX NAME".
SIZE_INDICES = [
    ("NIFTY 50", ["nifty50"]),
    ("NIFTY NEXT 50", ["niftynext50"]),
    ("NIFTY MIDCAP 150", ["niftymidcap150"]),
    ("NIFTY SMALLCAP 250", ["niftysmallcap250"]),
]

# Sector index name exactly as NSE's allIndices reports it -> candidate CSV names.
SECTOR_INDICES = {
    "NIFTY AUTO": ["niftyauto"],
    "NIFTY BANK": ["niftybank"],
    "NIFTY FMCG": ["niftyfmcg"],
    "NIFTY IT": ["niftyit"],
    "NIFTY MEDIA": ["niftymedia"],
    "NIFTY METAL": ["niftymetal"],
    "NIFTY PHARMA": ["niftypharma"],
    "NIFTY PSU BANK": ["niftypsubank"],
    "NIFTY PRIVATE BANK": ["nifty_privatebank", "niftyprivatebank", "niftypvtbank"],
    "NIFTY REALTY": ["niftyrealty"],
    "NIFTY HEALTHCARE INDEX": ["niftyhealthcare"],
    "NIFTY CONSUMER DURABLES": ["niftyconsumerdurables"],
    "NIFTY OIL & GAS": ["niftyoilgas"],
    "NIFTY FINANCIAL SERVICES": ["niftyfinance"],
    "NIFTY ENERGY": ["niftyenergy"],
}

_lock = threading.Lock()
_mem: dict = {}


def _symbols(csv_text: str) -> list[str]:
    return [row["Symbol"].strip() for row in csv.DictReader(io.StringIO(csv_text)) if row.get("Symbol")]


def _fetch(candidates: list[str]) -> list[str]:
    for name in candidates:
        text = nse.get_archive_csv(name)
        if text:
            return _symbols(text)
    return []


def _build() -> dict:
    nifty500 = _fetch(["nifty500"])
    size = {name: _fetch(c) for name, c in SIZE_INDICES}
    sectors = {name: _fetch(c) for name, c in SECTOR_INDICES.items()}
    return {
        "nifty500": nifty500,
        "size": size,
        "sectors": {k: v for k, v in sectors.items() if v},
    }


def get() -> dict:
    today = clock.now().date().isoformat()
    with _lock:
        if _mem.get("date") == today:
            return _mem["data"]
        path = CACHE_DIR / f"universe_{today}.json"
        if path.exists():
            data = json.loads(path.read_text())
        else:
            data = _build()
            if not data["nifty500"]:
                raise RuntimeError("Could not download the NIFTY 500 list from NSE")
            CACHE_DIR.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(data))
        data["index_of"] = {}
        for name, _ in SIZE_INDICES:
            for s in data["size"].get(name, []):
                data["index_of"].setdefault(s, name)
        data["sector_of"] = {}
        for sec, syms in data["sectors"].items():
            for s in syms:
                data["sector_of"].setdefault(s, sec)
        _mem.update(date=today, data=data)
        return data


def index_name(symbol: str) -> str:
    return get()["index_of"].get(symbol, "NIFTY 500")


def sector_name(symbol: str) -> str | None:
    return get()["sector_of"].get(symbol)
