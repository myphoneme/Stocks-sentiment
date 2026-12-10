# Stocks Sentiment: Morning Board

A one-page dashboard that follows the morning trading schedule. Each block is labelled with its
deadline, and the block for the current time is highlighted.

| # | Block | When | Source |
|---|-------|------|--------|
| 1 | Market sentiment: NASDAQ, Dow futures, FTSE, GIFT NIFTY, DXY | Before 09:00 | Yahoo Finance; GIFT NIFTY from NSE |
| 2 | Indices: NIFTY, BANK NIFTY, SENSEX, MIDCAP 100, SMALLCAP 100 | 09:00 – 09:10 | NSE; SENSEX from Yahoo |
| 3 | Sector heat map | 09:00 – 09:10 | NSE |
| 4 | EOD list: previous session's top NIFTY 500 performers | Before 09:20 | Yahoo daily history |
| 5 | Top 3–5 stocks from each green sector | Before 09:20 | NSE sectors; stock moves from NSE pre-open, then live |
| 6 | Top 20 at opening (10 gainers, 10 losers) | Before 09:20 | NSE pre-open auction, NIFTY 500 only |
| 7 | Hot stocks, real time | After 09:20 | Yahoo Finance, prices every 3 s |

## Charts

Click any stock name, its **Chart** button, or an index tile to open an in-page chart. It's built on
**TradingView Lightweight Charts** (v4.2.3, Apache 2.0, copied from the trading_view project's
`frontend/vendor/`) and follows the same conventions as that project's chart: IST time axis,
magnet crosshair, volume band, EMA 20 / EMA 50 / VWAP overlays.

- Timeframes: 1m, 5m, 15m, 1H, 1D. Intraday charts refresh every 3 seconds while open.
- Hot stocks also show their **Entry**, **Exit** and **Stop** levels as lines on the chart.
- **TradingView ↗** in the chart header opens the same symbol on tradingview.com.
- Link straight to a chart: `http://localhost:8000/#chart=RELIANCE&tf=15m`.

Candles come from `/api/candles?symbol=…&timeframe=…`, which returns the same shape as
trading_view's endpoint of the same name, with data from Yahoo Finance.

## Run it

```powershell
.\run.ps1
```

Then open http://localhost:8000. The first run creates `.venv` and installs `requirements.txt`.
The first page load of the day takes about 15 seconds while one year of NIFTY 500 history downloads.
That history is cached in `data/cache/` for the rest of the day.

## Refresh rates

During market hours (09:15–15:30 IST) two background loops on the server keep live data in memory,
so the page never waits on Yahoo:

| What | Every | How |
|---|---|---|
| Prices of the stocks on screen (hot stocks, green-sector picks) and the 5 index tiles | 3 s | Yahoo 1-minute bars, fetched in parallel |
| Full NIFTY 500 scan that decides which stocks are hot | 30 s | Yahoo batch download (~7 s) |
| Sector heat map | 3 s poll | NSE `allIndices`, which NSE itself only updates about every 30 s |
| Global markets | 60 s | Yahoo + NSE |

The page polls those blocks every 3 seconds, skips a poll while the previous one is still out,
and briefly flashes a price green or red when it changes. Hot-stock rows show how old their prices are.

## Rules used

- **Market mood:** +1 for each of NASDAQ, Dow futures, FTSE and GIFT NIFTY that is up; DXY counts the other way (a stronger dollar is negative for Indian equities). +2 or more is Positive, −2 or less is Negative, anything else is Mixed.
- **EOD list:** the 15 NIFTY 500 stocks with the biggest % gain in the last completed session.
- **Green sectors:** sector indices that are up on the day. For each one, its top 5 constituents by % change, counting only stocks that are up.
- **Hot stocks:** up at least 0.5% on the day, trading above today's open, within 1.5% of the day's high, and volume running at least 1.5× the 20-day average, pro-rated for the time of day. Ranked by % change × volume ratio, with the ratio capped at 5.
- **Entry / exit:** entry is the current price, exit is entry + 0.5 × ATR(14), and the stop is entry − 0.25 × ATR(14).
- **Exp. profit (10k):** the whole number of shares ₹10,000 buys × (exit − entry).

These are first-cut rules. Tune them in `app/market.py`; each rule sits next to the function that applies it. This is a screen, not investment advice.

## Data notes

- NSE's website APIs are free but unofficial, so NSE can change or block them. If a block fails, it shows "Update failed" and the other blocks keep working.
- Sectors without a published constituent list on NSE (for example Chemicals and Cement) appear in the heat map but not in the green-sector picks.

## Layout

```
app/
  main.py      FastAPI routes, one per block
  market.py    all calculations
  charts.py    candles + EMA/VWAP for the in-page chart
  nse.py       NSE API client
  universe.py  NIFTY 500, size-index and sector membership (NSE CSVs)
  clock.py     IST clock and schedule phases
  cache.py     small TTL cache
web/           the dashboard page (HTML, CSS, JS); chart.js is the chart panel
web/vendor/    Lightweight Charts library
```
