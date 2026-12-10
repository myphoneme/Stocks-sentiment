"""All dashboard numbers. NSE free APIs for Indian live/pre-open data, yfinance for global
markets, SENSEX, daily history (EOD, averages, 52-week range, ATR) and live stock candles."""
import math
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import time as time_
from pathlib import Path

import pandas as pd
import yfinance as yf

from . import charts, clock, nse, universe
from .cache import ttl_cache

CACHE_DIR = Path(__file__).resolve().parent.parent / "data" / "cache"
_yf_lock = threading.Lock()  # yfinance's batch download is not safe to run concurrently


def _yf_download(tickers, **kw) -> pd.DataFrame:
    with _yf_lock:
        return yf.download(tickers, progress=False, group_by="ticker", threads=True,
                           auto_adjust=False, **kw)


def _num(x, nd=2):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(x) else round(x, nd)


def _pct(a, b):
    return _num((a / b - 1) * 100) if a and b else None


# --------------------------------------------------------------------------- global block

GLOBAL_TICKERS = [
    ("NASDAQ", "^IXIC"),
    ("DOW FUTURES", "YM=F"),
    ("FTSE", "^FTSE"),
    ("DXY", "DX-Y.NYB"),
]


def _yf_last_two(ticker: str) -> dict:
    h = yf.Ticker(ticker).history(period="7d", interval="1d", auto_adjust=False)
    h = h.dropna(subset=["Close"])
    if len(h) < 2:
        return {}
    last, prev = h["Close"].iloc[-1], h["Close"].iloc[-2]
    return {
        "last": _num(last), "change": _num(last - prev), "pct": _pct(last, prev),
        "as_of": h.index[-1].strftime("%d %b"),
    }


@ttl_cache(60)
def sentiment() -> dict:
    items = []
    for name, t in GLOBAL_TICKERS:
        try:
            items.append({"name": name, "source": "Yahoo Finance", **_yf_last_two(t)})
        except Exception as e:  # one bad feed must not blank the block
            items.append({"name": name, "error": str(e)})
    try:
        g = nse.market_status().get("giftnifty") or {}
        items.insert(3, {
            "name": "GIFT NIFTY", "source": "NSE", "last": _num(g.get("LASTPRICE")),
            "change": _num(g.get("DAYCHANGE")), "pct": _num(g.get("PERCHANGE")),
            "as_of": g.get("TIMESTMP"),
        })
    except Exception as e:
        items.insert(3, {"name": "GIFT NIFTY", "error": str(e)})

    # Read for Indian equities: global indices up = good, a rising dollar (DXY) = bad.
    score = 0
    for it in items:
        p = it.get("pct")
        if p is None:
            continue
        s = (p > 0) - (p < 0)
        score += -s if it["name"] == "DXY" else s
    mood = "Positive" if score >= 2 else "Negative" if score <= -2 else "Mixed"
    return {"items": items, "score": score, "mood": mood}


# --------------------------------------------------------------------------- indices & sectors

INDEX_ROWS = [
    ("NIFTY", "NIFTY 50"),
    ("BANK NIFTY", "NIFTY BANK"),
    ("SENSEX", None),  # BSE index: not on NSE, comes from Yahoo
    ("MIDCAP", "NIFTY MIDCAP 100"),
    ("SMALL CAP", "NIFTY SMALLCAP 100"),
]


@ttl_cache(3)
def _all_indices() -> dict:
    return {d["index"]: d for d in nse.all_indices()}


def _index_row(label: str, d: dict) -> dict:
    return {
        "name": label, "nse_name": d["index"], "last": _num(d.get("last")),
        "change": _num(d.get("variation")), "pct": _num(d.get("percentChange")),
        "open": _num(d.get("open")), "high": _num(d.get("high")), "low": _num(d.get("low")),
        "prev_close": _num(d.get("previousClose")),
        "advances": d.get("advances"), "declines": d.get("declines"),
    }


@ttl_cache(60)
def _sensex_base() -> dict:
    return _yf_last_two("^BSESN")


@ttl_cache(1)
def indices() -> dict:
    """NSE gives previous close, open, breadth (updates ~every 30 s); during the session the
    price, high and low come from the 3-second Yahoo quotes so the tiles move in real time."""
    data = _all_indices()
    with _live_lock:
        iq = dict(_live.get("index_quotes") or {})
    live_now = _session_live()
    rows = []
    for label, nse_name in INDEX_ROWS:
        try:
            if nse_name is None:
                row = {"name": label, **_sensex_base()}
                row["prev_close"] = _num(row["last"] - row["change"])
            elif nse_name in data:
                row = _index_row(label, data[nse_name])
            else:
                rows.append({"name": label, "error": f"{nse_name} missing from NSE feed"})
                continue
        except Exception as e:
            rows.append({"name": label, "error": str(e)})
            continue
        q = iq.get(label) if live_now else None
        if q and row.get("prev_close"):
            row["last"] = _num(q["price"])
            row["change"] = _num(q["price"] - row["prev_close"])
            row["pct"] = _pct(q["price"], row["prev_close"])
            if row.get("high") is not None:
                row["high"] = _num(max(row["high"], q["high"]))
                row["low"] = _num(min(row["low"], q["low"]))
        rows.append(row)
    return {"items": rows}


@ttl_cache(3)
def sectors() -> dict:
    data = _all_indices()
    rows = [_index_row(d["index"].replace("NIFTY ", "").replace(" INDEX", ""), d) for d in data.values()
            if d.get("key") == "SECTORAL INDICES" or d["index"] in universe.SECTOR_INDICES]
    seen, out = set(), []
    for r in sorted(rows, key=lambda r: r["pct"] if r["pct"] is not None else -999, reverse=True):
        if r["nse_name"] not in seen:
            seen.add(r["nse_name"])
            out.append(r)
    return {"items": out}


# --------------------------------------------------------------------------- daily history

_hist_lock = threading.Lock()
_hist: dict = {}


def _history_key() -> str:
    n = clock.now()
    return f"{n.date().isoformat()}_{'post' if clock.after_close(n) else 'pre'}"


def history() -> pd.DataFrame:
    """One year of daily candles for NIFTY 500, cached per day (refetched after the close)."""
    key = _history_key()
    with _hist_lock:
        if _hist.get("key") == key:
            return _hist["df"]
        path = CACHE_DIR / f"history_{key}.pkl"
        if path.exists():
            df = pd.read_pickle(path)
        else:
            syms = universe.get()["nifty500"]
            df = _yf_download([s + ".NS" for s in syms], period="1y", interval="1d")
            CACHE_DIR.mkdir(parents=True, exist_ok=True)
            df.to_pickle(path)
        _hist.update(key=key, df=df)
        return df


def _completed(df: pd.DataFrame) -> pd.DataFrame:
    """Drop today's still-forming candle unless the market has closed."""
    n = clock.now()
    df = df.dropna(subset=["Close"])
    if not clock.after_close(n):
        df = df[df.index.date < n.date()]
    return df


@ttl_cache(300)
def stats() -> dict:
    """Per-symbol figures from completed sessions: last close, EOD move, averages, ranges, ATR."""
    df = history()
    out = {}
    for sym in universe.get()["nifty500"]:
        t = sym + ".NS"
        if t not in df.columns.get_level_values(0):
            continue
        h = _completed(df[t])
        if len(h) < 21:
            continue
        c, hi, lo, v = h["Close"], h["High"], h["Low"], h["Volume"]
        tr = pd.concat([hi - lo, (hi - c.shift()).abs(), (lo - c.shift()).abs()], axis=1).max(axis=1)
        out[sym] = {
            "eod_date": h.index[-1].date(),
            "close": float(c.iloc[-1]),
            "prev_close": float(c.iloc[-2]),
            "eod_high": float(hi.iloc[-1]), "eod_low": float(lo.iloc[-1]),
            "eod_volume": float(v.iloc[-1]),
            "avg_vol20": float(v.iloc[-21:-1].mean()),  # 20 sessions before the EOD day
            "avg_vol20_now": float(v.iloc[-20:].mean()),  # 20 sessions up to the EOD day
            "hi52": float(hi.iloc[-252:].max()), "lo52": float(lo.iloc[-252:].min()),
            "atr14": float(tr.iloc[-14:].mean()),
        }
    return out


# --------------------------------------------------------------------------- EOD list

@ttl_cache(300)
def eod(limit: int = 15) -> dict:
    """Previous session's top performing NIFTY 500 stocks (by % change)."""
    st = stats()
    if not st:
        return {"items": [], "note": "No history available yet"}
    latest = max(s["eod_date"] for s in st.values())
    rows = []
    for sym, s in st.items():
        if s["eod_date"] != latest:
            continue
        rows.append({
            "symbol": sym, "index": universe.index_name(sym), "sector": universe.sector_name(sym),
            "close": _num(s["close"]), "pct": _pct(s["close"], s["prev_close"]),
            "high": _num(s["eod_high"]), "low": _num(s["eod_low"]),
            "volume": int(s["eod_volume"]),
            "vol_x": _num(s["eod_volume"] / s["avg_vol20"]) if s["avg_vol20"] else None,
        })
    rows.sort(key=lambda r: r["pct"] or -999, reverse=True)
    return {"session": latest.strftime("%a %d %b %Y"), "items": rows[:limit]}


# --------------------------------------------------------------------------- live quotes

#
# Two background loops keep live data in memory, so requests never wait on Yahoo:
#   scan loop   every 30 s: today's candle for all NIFTY 500 stocks (~7 s), decides what is hot
#   quote loop  every  3 s: fresh 1-minute data for the stocks on screen (hot + green-sector picks)

SCAN_EVERY = 30
QUOTE_EVERY = 3
_live = {"scan": {}, "scan_at": 0.0, "quotes": {}, "index_quotes": {}, "quotes_at": 0.0}
_live_lock = threading.Lock()


def live() -> dict:
    """symbol -> today's open/high/low/price/volume: the latest scan with the 3-second quotes laid
    over it. Empty when there is no session today (weekend / holiday / before the open)."""
    with _live_lock:
        scan, quotes = _live["scan"], _live["quotes"]
    merged = dict(scan)
    for sym, q in quotes.items():
        base = merged.get(sym)
        if base:
            merged[sym] = {"open": base["open"], "high": max(base["high"], q["high"]),
                           "low": min(base["low"], q["low"]), "price": q["price"],
                           "volume": max(base["volume"], q["volume"])}
    return merged


def quotes_age() -> float | None:
    with _live_lock:
        at = _live["quotes_at"] or _live["scan_at"]
    return round(time.time() - at, 1) if at else None


def _fetch_quotes(tickers: dict[str, str]) -> dict:
    """{key: yahoo ticker} -> {key: today's high/low/price/volume} from 1-minute bars. One request
    per ticker in parallel (Ticker.history, not the batch downloader, so it can run alongside the scan)."""
    today = clock.now().date()

    def one(item):
        key, ticker = item
        h = yf.Ticker(ticker).history(period="1d", interval="1m", auto_adjust=False)
        h = h.dropna(subset=["Close"])
        if h.empty or h.index[-1].date() != today:
            return key, None
        return key, {"high": float(h["High"].max()), "low": float(h["Low"].min()),
                     "price": float(h["Close"].iloc[-1]), "volume": float(h["Volume"].sum())}

    out = {}
    with ThreadPoolExecutor(max_workers=8) as pool:
        for key, q in pool.map(one, tickers.items()):
            if q:
                out[key] = q
    return out


def _session_live(n=None) -> bool:
    n = n or clock.now()
    return clock.is_trading_day(n) and clock.MARKET_OPEN <= n.time() <= time_(15, 35)


def _scan_loop():
    while True:
        t0 = time.time()
        n = clock.now()
        # During the session; and once after a restart so a late start still shows today's data.
        if _session_live(n) or (not _live["scan_at"] and clock.is_trading_day(n) and n.time() >= clock.MARKET_OPEN):
            try:
                scan = _scan()
                with _live_lock:
                    _live.update(scan=scan, scan_at=time.time())
            except Exception as e:
                print("scan failed:", e)
        time.sleep(max(1.0, SCAN_EVERY - (time.time() - t0)))


def _quote_loop():
    while True:
        t0 = time.time()
        if _session_live() and _live["scan"]:
            try:
                watch = {r["symbol"] for r in hot_stocks()["items"]}
                watch |= {x["symbol"] for s in sector_picks()["items"] for x in s["stocks"]}
                tickers = {s: s + ".NS" for s in watch}
                tickers.update({"@" + name: t for name, t in charts.INDEX_TICKERS.items()})
                q = _fetch_quotes(tickers)
                idx = {k[1:]: v for k, v in q.items() if k.startswith("@")}
                stocks = {k: v for k, v in q.items() if not k.startswith("@")}
                with _live_lock:
                    _live.update(quotes=stocks, index_quotes=idx, quotes_at=time.time())
            except Exception as e:
                print("quote refresh failed:", e)
        time.sleep(max(0.2, QUOTE_EVERY - (time.time() - t0)))


def start_background() -> None:
    for fn in (_scan_loop, _quote_loop):
        threading.Thread(target=fn, daemon=True, name=fn.__name__).start()


def _scan() -> dict:
    """Today's forming daily candle for every NIFTY 500 stock."""
    n = clock.now()
    if not clock.is_trading_day(n) or n.time() < clock.MARKET_OPEN:
        return {}
    syms = universe.get()["nifty500"]
    df = _yf_download([s + ".NS" for s in syms], period="1d", interval="1d")
    out = {}
    for sym in syms:
        t = sym + ".NS"
        if t not in df.columns.get_level_values(0):
            continue
        row = df[t].dropna(subset=["Close"])
        if row.empty or row.index[-1].date() != n.date():
            continue
        r = row.iloc[-1]
        out[sym] = {"open": float(r["Open"]), "high": float(r["High"]), "low": float(r["Low"]),
                    "price": float(r["Close"]), "volume": float(r["Volume"])}
    return out


@ttl_cache(60)
def _pre_open() -> dict:
    out = {}
    for d in nse.pre_open_all():
        m = d.get("metadata", {})
        if m.get("symbol"):
            out[m["symbol"]] = m
    return out


def _today_moves() -> tuple[dict, str]:
    """symbol -> % change today. Live candles once trading starts, pre-open (IEP) before that."""
    lv = live()
    if lv:
        st = stats()
        return ({s: _pct(q["price"], st[s]["close"]) for s, q in lv.items() if s in st},
                "live (Yahoo Finance, every 3 s)")
    return ({s: _num(m.get("pChange")) for s, m in _pre_open().items()}, "NSE pre-open")


# --------------------------------------------------------------------------- green-sector picks

@ttl_cache(2)
def sector_picks(per_sector: int = 5) -> dict:
    u = universe.get()
    moves, source = _today_moves()
    green = [s for s in sectors()["items"] if (s["pct"] or 0) > 0 and s["nse_name"] in u["sectors"]]
    out = []
    for sec in green:
        stocks = [{"symbol": sym, "pct": moves[sym], "index": universe.index_name(sym)}
                  for sym in u["sectors"][sec["nse_name"]] if moves.get(sym) is not None]
        stocks = sorted((x for x in stocks if x["pct"] > 0), key=lambda x: x["pct"], reverse=True)
        out.append({"sector": sec["name"], "nse_name": sec["nse_name"], "pct": sec["pct"],
                    "stocks": stocks[:per_sector]})
    return {"source": source, "items": out}


# --------------------------------------------------------------------------- opening movers

@ttl_cache(60)
def opening_movers(n: int = 10) -> dict:
    """Top gainers and losers at the open, from NSE's pre-open auction, NIFTY 500 only
    (keeps illiquid penny stocks out)."""
    u = set(universe.get()["nifty500"])
    rows = []
    for sym, m in _pre_open().items():
        if sym not in u or m.get("pChange") is None:
            continue
        rows.append({
            "symbol": sym, "index": universe.index_name(sym),
            "prev_close": _num(m.get("previousClose")), "open": _num(m.get("lastPrice")),
            "pct": _num(m.get("pChange")), "qty": m.get("finalQuantity"),
        })
    rows.sort(key=lambda r: r["pct"], reverse=True)
    return {"gainers": rows[:n], "losers": list(reversed(rows[-n:])) if len(rows) >= n else []}


# --------------------------------------------------------------------------- hot stocks

CAPITAL = 10_000
TARGET_ATR = 0.5   # exit = entry + 0.5 x ATR(14)
STOP_ATR = 0.25    # stop = entry - 0.25 x ATR(14)


@ttl_cache(1)
def hot_stocks(limit: int = 15) -> dict:
    """Stocks performing strongly right now:
    up >= 0.5% on the day, trading above today's open, within 1.5% of the day's high,
    and volume running >= 1.5x the 20-day average (pro-rated for time of day).
    Ranked by % change x volume ratio (ratio capped at 5)."""
    lv = live()
    if not lv:
        if _session_live() and not _live["scan_at"]:
            return {"items": [], "note": "Loading live prices… (first scan of all NIFTY 500 stocks takes about 10 seconds)"}
        return {"items": [], "note": "No live session right now. Hot stocks start once the market opens (09:15 IST)."}
    st = stats()
    frac = clock.session_fraction()
    rows = []
    for sym, q in lv.items():
        s = st.get(sym)
        if not s or not s["avg_vol20_now"]:
            continue
        price, pct = q["price"], _pct(q["price"], s["close"])
        rvol = q["volume"] / (s["avg_vol20_now"] * frac)
        if pct is None or pct < 0.5 or price <= q["open"] or price < q["high"] * 0.985 or rvol < 1.5:
            continue
        atr = s["atr14"]
        entry = price
        exit_ = entry + TARGET_ATR * atr
        qty = int(CAPITAL // entry)
        rows.append({
            "symbol": sym, "index": universe.index_name(sym), "sector": universe.sector_name(sym),
            "price": _num(price), "pct": pct,
            "low": _num(q["low"]), "high": _num(q["high"]),
            "volume": int(q["volume"]), "avg_volume": int(s["avg_vol20_now"]), "vol_x": _num(rvol),
            "hi52": _num(max(s["hi52"], q["high"])), "lo52": _num(min(s["lo52"], q["low"])),
            "entry": _num(entry), "exit": _num(exit_), "stop": _num(entry - STOP_ATR * atr),
            "qty": qty, "profit_10k": _num(qty * (exit_ - entry)),
            "score": pct * min(rvol, 5),
        })
    rows.sort(key=lambda r: r["score"], reverse=True)
    return {"items": rows[:limit], "session_elapsed": round(frac * 100), "quotes_age": quotes_age()}


def warm() -> None:
    """Pre-load the slow pieces at startup so the first page load is quick."""
    try:
        universe.get()
        stats()
        start_background()
    except Exception as e:
        print("warm-up failed:", e)
