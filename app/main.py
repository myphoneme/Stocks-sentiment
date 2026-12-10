"""FastAPI app: JSON endpoints for each block of the morning schedule + the dashboard page."""
import threading
import traceback
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import charts, clock, market

WEB = Path(__file__).resolve().parent.parent / "web"

app = FastAPI(title="Stocks Sentiment")


@app.on_event("startup")
def _startup():
    threading.Thread(target=market.warm, daemon=True).start()


def _serve(fn, *args):
    try:
        data = fn(*args)
        return JSONResponse({"ok": True, "as_of": clock.now().strftime("%H:%M:%S"), **data})
    except Exception as e:
        traceback.print_exc()
        return JSONResponse({"ok": False, "error": f"{type(e).__name__}: {e}"}, status_code=502)


@app.get("/api/clock")
def api_clock():
    n = clock.now()
    return {"time": n.strftime("%H:%M:%S"), "date": n.strftime("%a %d %b %Y"),
            "phase": clock.current_phase(n), "phases": clock.PHASES,
            "market_open": clock.market_is_open(n)}


@app.get("/api/sentiment")
def api_sentiment():
    return _serve(market.sentiment)


@app.get("/api/indices")
def api_indices():
    return _serve(market.indices)


@app.get("/api/sectors")
def api_sectors():
    return _serve(market.sectors)


@app.get("/api/eod")
def api_eod():
    return _serve(market.eod)


@app.get("/api/sector-picks")
def api_sector_picks():
    return _serve(market.sector_picks)


@app.get("/api/opening-movers")
def api_opening_movers():
    return _serve(market.opening_movers)


@app.get("/api/hot-stocks")
def api_hot_stocks():
    return _serve(market.hot_stocks)


@app.get("/api/candles")
def api_candles(symbol: str, timeframe: str = "5m"):
    try:
        return charts.candles(symbol.upper(), timeframe)
    except ValueError as e:
        return JSONResponse({"ok": False, "error": str(e)}, status_code=404)
    except Exception as e:
        traceback.print_exc()
        return JSONResponse({"ok": False, "error": f"{type(e).__name__}: {e}"}, status_code=502)


@app.get("/")
def index():
    return FileResponse(WEB / "index.html")


app.mount("/static", StaticFiles(directory=WEB), name="static")
