"""Indian market clock: IST time and which part of the morning schedule we are in."""
from datetime import datetime, time, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))

MARKET_OPEN = time(9, 15)
MARKET_CLOSE = time(15, 30)
SESSION_MINUTES = 375  # 09:15 -> 15:30

# Anuj's schedule. Each block has a deadline; the dashboard highlights the active one.
PHASES = [
    {"key": "sentiment", "label": "Market sentiment", "until": "09:00"},
    {"key": "indices", "label": "Indices & sector heat map", "until": "09:10"},
    {"key": "prep", "label": "EOD list, sector picks, opening movers", "until": "09:20"},
    {"key": "live", "label": "Hot stocks (real time)", "until": "15:30"},
]


def now() -> datetime:
    return datetime.now(IST)


def is_trading_day(d: datetime) -> bool:
    # Weekends only. NSE holidays are detected from the data itself (no live candle for today).
    return d.weekday() < 5


def market_is_open(d: datetime | None = None) -> bool:
    d = d or now()
    return is_trading_day(d) and MARKET_OPEN <= d.time() <= MARKET_CLOSE


def after_close(d: datetime | None = None) -> bool:
    d = d or now()
    return d.time() > time(15, 40)


def session_fraction(d: datetime | None = None) -> float:
    """Share of the trading session elapsed (0.05 floor so early volume ratios stay sane)."""
    d = d or now()
    if not market_is_open(d):
        return 1.0
    mins = (d.hour * 60 + d.minute) - (9 * 60 + 15)
    return max(0.05, min(1.0, mins / SESSION_MINUTES))


def current_phase(d: datetime | None = None) -> str:
    d = d or now()
    t = d.strftime("%H:%M")
    for p in PHASES:
        if t < p["until"]:
            return p["key"]
    return "closed"
