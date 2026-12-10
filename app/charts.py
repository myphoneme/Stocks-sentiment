"""Candles for the in-page chart (TradingView Lightweight Charts).

Same response shape as the trading_view project's /api/candles: candles + volume as
{time (UTC epoch seconds), ...}, so its chart conventions carry over unchanged. Data from
yfinance; EMA 20/50 and VWAP are computed here so the browser only draws."""
import pandas as pd
import yfinance as yf

from . import universe
from .cache import ttl_cache

# Index tiles on the dashboard open charts too.
INDEX_TICKERS = {
    "NIFTY": "^NSEI",
    "BANK NIFTY": "^NSEBANK",
    "SENSEX": "^BSESN",
    "MIDCAP": "NIFTY_MIDCAP_100.NS",
    "SMALL CAP": "^CNXSC",
}

# timeframe -> (yfinance interval, how much history to load). Yahoo caps 1m at ~7 days
# and 5m/15m at 60 days.
TIMEFRAMES = {
    "1m": ("1m", "5d"),
    "5m": ("5m", "1mo"),
    "15m": ("15m", "1mo"),
    "1h": ("60m", "6mo"),
    "1d": ("1d", "2y"),
}

UP_VOL = "rgba(83,197,86,0.40)"
DOWN_VOL = "rgba(235,98,99,0.40)"


def _ticker(symbol: str) -> str:
    if symbol in INDEX_TICKERS:
        return INDEX_TICKERS[symbol]
    if symbol in set(universe.get()["nifty500"]):
        return symbol + ".NS"
    raise ValueError(f"Unknown symbol {symbol!r} (NIFTY 500 stocks and the dashboard indices only)")


def _series(times, values) -> list[dict]:
    return [{"time": t, "value": round(float(v), 2)} for t, v in zip(times, values) if pd.notna(v)]


def _daily_from_hourly(tk) -> pd.DataFrame:
    h = tk.history(period="2y", interval="60m", auto_adjust=False).dropna(subset=["Close"])
    if h.empty:
        return h
    h.index = h.index.tz_convert("Asia/Kolkata")
    d = h.groupby(h.index.normalize()).agg(
        {"Open": "first", "High": "max", "Low": "min", "Close": "last", "Volume": "sum"})
    return d


@ttl_cache(30)
def candles(symbol: str, timeframe: str) -> dict:
    if timeframe not in TIMEFRAMES:
        raise ValueError(f"Unknown timeframe {timeframe!r}")
    interval, period = TIMEFRAMES[timeframe]
    tk = yf.Ticker(_ticker(symbol))
    df = tk.history(period=period, interval=interval, auto_adjust=False)
    df = df.dropna(subset=["Open", "High", "Low", "Close"])
    if timeframe == "1d" and len(df) < 30:
        # Yahoo keeps almost no daily history for some NSE indices (Midcap 100, Smallcap 100)
        # but does keep hourly bars: build the daily candles from those.
        df = _daily_from_hourly(tk)
    if df.empty:
        raise ValueError(f"No {timeframe} data for {symbol}")

    times = [int(ts.timestamp()) for ts in df.index]
    o, h, l, c, v = df["Open"], df["High"], df["Low"], df["Close"], df["Volume"].fillna(0)

    out = {
        "symbol": symbol,
        "timeframe": timeframe,
        "candles": [
            {"time": t, "open": round(float(a), 2), "high": round(float(b), 2),
             "low": round(float(x), 2), "close": round(float(y), 2)}
            for t, a, b, x, y in zip(times, o, h, l, c)
        ],
        "volume": [
            {"time": t, "value": float(vol), "color": UP_VOL if y >= a else DOWN_VOL}
            for t, vol, a, y in zip(times, v, o, c)
        ],
        "ema20": _series(times, c.ewm(span=20, adjust=False).mean()),
        "ema50": _series(times, c.ewm(span=50, adjust=False).mean()),
        "vwap": [],
    }
    # VWAP resets each IST trading day; meaningless on daily bars and on indices (no volume).
    if timeframe != "1d" and v.sum() > 0:
        typical = (h + l + c) / 3
        day = df.index.tz_convert("Asia/Kolkata").date
        pv = (typical * v).groupby(day).cumsum()
        vv = v.groupby(day).cumsum()
        out["vwap"] = _series(times, pv / vv.where(vv > 0))  # NaN until the day's first traded bar
    return out
