// In-page chart, built on TradingView Lightweight Charts (v4, vendored).
// Conventions carried over from the trading_view project's chart: IST time axis
// (the library formats in UTC, so the display shifts and the data stays UTC),
// magnet crosshair, volume in a bottom band, EMA 20/50 and VWAP overlays,
// fixed bar spacing scrolled to the newest bar.
(function () {
  const MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  const BAR_SPACING = 8;
  const P = {
    bg: "#191919", text: "#b2b5be", grid: "#262626", border: "#3a3a3a",
    up: "#53c556", down: "#eb6263", ema20: "#5b8def", ema50: "#a78bfa", vwap: "#ff6b27",
    cross: "#758696", crossLabel: "#3c4759", entry: "#efefef",
  };
  const TF_LABEL = { "1m": "1m", "5m": "5m", "15m": "15m", "1h": "1H", "1d": "1D" };

  const p2 = (n) => String(n).padStart(2, "0");
  function ist(s) {
    const d = new Date(s * 1000 + 5.5 * 3600 * 1000);
    return { y: d.getUTCFullYear(), mo: d.getUTCMonth(), day: d.getUTCDate(), h: d.getUTCHours(), mi: d.getUTCMinutes() };
  }
  function tickMark(s, type) {
    const t = ist(s);
    if (type === 0) return String(t.y);
    if (type === 1) return MON[t.mo];
    if (type === 2) return t.day + " " + MON[t.mo];
    return p2(t.h) + ":" + p2(t.mi);
  }
  const fmtIST = (s) => { const t = ist(s); return `${p2(t.day)} ${MON[t.mo]} ${t.y} ${p2(t.h)}:${p2(t.mi)}`; };

  const dlg = document.getElementById("chart-dlg");
  const host = document.getElementById("ch-host");
  const status = document.getElementById("ch-status");
  const state = { symbol: null, tf: "5m", ctx: {}, on: { ema20: true, ema50: true, vwap: true, volume: true }, timer: null, req: 0, last: null };
  let chart, price, volume, ema20, ema50, vwap, levelLines = [];

  function build() {
    chart = LightweightCharts.createChart(host, {
      layout: { background: { type: LightweightCharts.ColorType.Solid, color: P.bg }, textColor: P.text,
                fontFamily: "system-ui, -apple-system, 'Segoe UI', sans-serif", attributionLogo: false },
      grid: { vertLines: { color: P.grid }, horzLines: { color: P.grid } },
      rightPriceScale: { borderColor: P.border },
      timeScale: { borderColor: P.border, timeVisible: true, secondsVisible: false, tickMarkFormatter: tickMark },
      crosshair: {
        mode: LightweightCharts.CrosshairMode.Magnet,
        vertLine: { color: P.cross, width: 1, style: LightweightCharts.LineStyle.Dashed, labelBackgroundColor: P.crossLabel },
        horzLine: { color: P.cross, width: 1, style: LightweightCharts.LineStyle.Dashed, labelBackgroundColor: P.crossLabel },
      },
      localization: { timeFormatter: fmtIST, priceFormatter: (v) => v.toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 }) },
      autoSize: true,
    });
    price = chart.addCandlestickSeries({ upColor: P.up, downColor: P.down, borderUpColor: P.up, borderDownColor: P.down,
                                         wickUpColor: P.up, wickDownColor: P.down });
    volume = chart.addHistogramSeries({ priceFormat: { type: "volume" }, priceScaleId: "vol", lastValueVisible: false, priceLineVisible: false });
    chart.priceScale("vol").applyOptions({ scaleMargins: { top: 0.84, bottom: 0 } });
    const line = (c) => chart.addLineSeries({ color: c, lineWidth: 2, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false });
    ema20 = line(P.ema20); ema50 = line(P.ema50); vwap = line(P.vwap);
    chart.subscribeCrosshairMove(readout);
  }

  // OHLC readout follows the crosshair, falls back to the latest bar.
  function readout(param) {
    const el = document.getElementById("ch-ohlc");
    let bar = param && param.time && param.seriesData ? param.seriesData.get(price) : null;
    if (!bar && state.last && state.last.candles.length) bar = state.last.candles[state.last.candles.length - 1];
    if (!bar) { el.innerHTML = ""; return; }
    const f = (v) => v.toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
    const cls = bar.close >= bar.open ? "up" : "down";
    el.innerHTML = `<span>O <b class="${cls}">${f(bar.open)}</b></span><span>H <b class="${cls}">${f(bar.high)}</b></span>` +
                   `<span>L <b class="${cls}">${f(bar.low)}</b></span><span>C <b class="${cls}">${f(bar.close)}</b></span>`;
  }

  function drawLevels() {
    levelLines.forEach((l) => { try { price.removePriceLine(l); } catch (e) {} });
    levelLines = [];
    const lv = (state.ctx[state.symbol] || {}).levels;
    const box = document.getElementById("ch-levels");
    if (!lv) { box.innerHTML = ""; return; }
    const add = (p, color, title, style) => levelLines.push(price.createPriceLine({ price: p, color, lineWidth: 1, lineStyle: style, axisLabelVisible: true, title }));
    add(lv.entry, P.entry, "Entry", LightweightCharts.LineStyle.Solid);
    add(lv.exit, P.up, "Exit", LightweightCharts.LineStyle.Dashed);
    add(lv.stop, P.down, "Stop", LightweightCharts.LineStyle.Dotted);
    box.innerHTML = `<span><i style="background:${P.entry}"></i>Entry ${lv.entry}</span>` +
                    `<span><i style="background:${P.up}"></i>Exit ${lv.exit}</span>` +
                    `<span><i style="background:${P.down}"></i>Stop ${lv.stop}</span>`;
  }

  function apply(keepView) {
    const d = state.last;
    if (!d) return;
    const view = keepView ? chart.timeScale().getVisibleLogicalRange() : null;
    price.setData(d.candles);
    volume.setData(state.on.volume ? d.volume : []);
    ema20.setData(state.on.ema20 ? d.ema20 : []);
    ema50.setData(state.on.ema50 ? d.ema50 : []);
    vwap.setData(state.on.vwap ? d.vwap : []);
    if (view) chart.timeScale().setVisibleLogicalRange(view);
    else {
      chart.timeScale().applyOptions({ barSpacing: BAR_SPACING, rightOffset: 6 });
      chart.timeScale().scrollToPosition(0, false);
    }
    readout(null);
  }

  async function load(keepView) {
    if (keepView && state.busy) return;  // background refresh: skip if the last one is still out
    state.busy = true;
    const my = ++state.req;
    if (!keepView) status.textContent = "Loading…";
    try {
      const r = await fetch(`/api/candles?symbol=${encodeURIComponent(state.symbol)}&timeframe=${state.tf}`);
      const d = await r.json();
      if (my !== state.req) return;  // a newer request (other symbol/timeframe) won
      if (!r.ok) throw new Error(d.error || r.statusText);
      state.last = d;
      apply(keepView);
      const lastT = d.candles.length ? d.candles[d.candles.length - 1].time : null;
      const t = lastT == null ? "–" : state.tf === "1d" ? fmtIST(lastT).slice(0, 11) : fmtIST(lastT) + " IST";
      status.textContent = `${d.candles.length} bars · last bar ${t} · Yahoo Finance` + (d.vwap.length || state.tf === "1d" ? "" : " · no VWAP (no volume)");
    } catch (e) {
      if (my === state.req) status.textContent = "Chart failed to load: " + e.message;
    } finally {
      if (my === state.req) state.busy = false;
    }
  }

  function setTf(tf) {
    state.tf = tf;
    document.querySelectorAll("#ch-tf button").forEach((b) => b.classList.toggle("on", b.dataset.tf === tf));
    load(false);
  }

  // TradingView symbols for the dashboard's index tiles; stocks map to NSE:<SYMBOL>.
  const TV_INDEX = { "NIFTY": "NSE:NIFTY", "BANK NIFTY": "NSE:BANKNIFTY", "SENSEX": "BSE:SENSEX",
                     "MIDCAP": "NSE:CNXMIDCAP", "SMALL CAP": "NSE:CNXSMALLCAP" };

  function header() {
    const symbol = state.symbol, c = state.ctx[symbol] || {};
    document.getElementById("ch-sym").textContent = symbol;
    document.getElementById("ch-sub").textContent = [c.index, c.sector && c.sector.replace("NIFTY ", "")].filter(Boolean).join(" · ");
    document.getElementById("ch-tv").href = TV_INDEX[symbol]
      ? `https://www.tradingview.com/chart/?symbol=${encodeURIComponent(TV_INDEX[symbol])}`
      : tvUrl(symbol);
  }

  function open(symbol) {
    if (!chart) build();
    state.symbol = symbol;
    state.last = null;
    header();
    price.setData([]); volume.setData([]); ema20.setData([]); ema50.setData([]); vwap.setData([]);
    drawLevels();
    if (!dlg.open) dlg.showModal();
    setTf(state.tf);
    clearInterval(state.timer);
    state.timer = setInterval(() => { if (!document.hidden && state.tf !== "1d") load(true); }, 3000);
  }

  // ---- wiring
  document.getElementById("ch-tf").innerHTML = Object.keys(TF_LABEL).map((k) => `<button type="button" data-tf="${k}">${TF_LABEL[k]}</button>`).join("");
  document.getElementById("ch-tf").addEventListener("click", (e) => { const b = e.target.closest("button"); if (b) setTf(b.dataset.tf); });
  document.querySelectorAll("#ch-toggles input").forEach((cb) => cb.addEventListener("change", () => { state.on[cb.value] = cb.checked; apply(true); }));
  document.getElementById("ch-close").addEventListener("click", () => dlg.close());
  dlg.addEventListener("close", () => clearInterval(state.timer));
  dlg.addEventListener("click", (e) => { if (e.target === dlg) dlg.close(); });  // click on backdrop
  document.addEventListener("click", (e) => {
    const t = e.target.closest("[data-chart]");
    if (!t) return;
    e.preventDefault();
    open(t.dataset.chart);
  });

  // Link straight to a chart: /#chart=RELIANCE or /#chart=RELIANCE&tf=15m
  function fromHash() {
    const h = new URLSearchParams(location.hash.slice(1));
    if (!h.get("chart")) return;
    if (TF_LABEL[h.get("tf")]) state.tf = h.get("tf");
    open(h.get("chart").toUpperCase());
  }
  window.addEventListener("hashchange", fromHash);
  window.addEventListener("load", fromHash);

  document.addEventListener("keydown", (e) => {
    const t = e.target.closest && e.target.closest("[data-chart][role=button]");
    if (t && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); open(t.dataset.chart); }
  });

  window.Chart = {
    // Renderers register what they know about a symbol so the chart header and levels can show it.
    note(symbol, info) {
      const before = JSON.stringify(state.ctx[symbol] || {});
      state.ctx[symbol] = Object.assign(state.ctx[symbol] || {}, info);
      // The open chart picks up details that arrive after it (e.g. opened from a link before the tables loaded).
      if (dlg.open && symbol === state.symbol && JSON.stringify(state.ctx[symbol]) !== before) { header(); drawLevels(); }
    },
    open,
  };
})();
