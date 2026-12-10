// Morning Board: each block polls its own endpoint on its own interval.

const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

const nf = (v, d = 2) => (v == null ? "–" : Number(v).toLocaleString("en-IN", { minimumFractionDigits: d, maximumFractionDigits: d }));

// Indian volume style: 1.73 Cr, 23.2 L, 45.6 K
function vol(v) {
  if (v == null) return "–";
  if (v >= 1e7) return (v / 1e7).toFixed(2) + " Cr";
  if (v >= 1e5) return (v / 1e5).toFixed(1) + " L";
  if (v >= 1e3) return (v / 1e3).toFixed(1) + " K";
  return String(Math.round(v));
}

// Change always carries a sign and an arrow, so up/down never relies on colour alone.
function chg(pct, abs) {
  if (pct == null) return '<span class="muted">–</span>';
  const cls = pct > 0 ? "up" : pct < 0 ? "down" : "muted";
  const arrow = pct > 0 ? "▲" : pct < 0 ? "▼" : "■";
  const a = abs != null ? `${abs > 0 ? "+" : ""}${nf(abs)} ` : "";
  return `<span class="${cls}">${arrow} ${a}(${pct > 0 ? "+" : ""}${nf(pct)}%)</span>`;
}

// TradingView symbol: NSE:M_M for M&M, NSE:BAJAJ_AUTO for BAJAJ-AUTO
const tvUrl = (sym) => `https://www.tradingview.com/chart/?symbol=${encodeURIComponent("NSE:" + sym.replace(/[&-]/g, "_"))}`;
// Every stock opens the in-page chart (chart.js); TradingView itself is one click further, inside it.
const note = (r, extra) => window.Chart && Chart.note(r.symbol, Object.assign({ index: r.index, sector: r.sector }, extra));
const symCell = (r, showSector = false) => {
  note(r);
  return `<a href="#" class="sym" data-chart="${esc(r.symbol)}">${esc(r.symbol)}</a><span class="tag">${esc(r.index)}${showSector && r.sector ? " · " + esc(r.sector.replace("NIFTY ", "")) : ""}</span>`;
};
const chartBtn = (sym) => `<button type="button" class="chart-btn" data-chart="${esc(sym)}">Chart</button>`;

function table(el, headers, rows, emptyMsg) {
  const head = "<thead><tr>" + headers.map((h) => `<th class="${h.l ? "l" : ""}">${esc(h.t ?? h)}</th>`).join("") + "</tr></thead>";
  const body = rows.length
    ? "<tbody>" + rows.join("") + "</tbody>"
    : `<tbody><tr><td class="empty" colspan="${headers.length}">${esc(emptyMsg)}</td></tr></tbody>`;
  el.innerHTML = head + body;
}

function stamp(section, data, err) {
  const s = section.querySelector("[data-stamp]");
  if (!s) return;
  s.classList.toggle("err", !!err);
  s.textContent = err ? `Update failed · ${err}` : `Updated ${data.as_of} IST` + (data.quotes_age != null ? ` · prices ${data.quotes_age}s old` : "");
}

// ----------------------------------------------------------------- renderers

function tile(it, sub, chartable = false) {
  if (it.error) return `<div class="tile"><div class="name">${esc(it.name)}</div><div class="error">Unavailable</div><div class="sub">${esc(it.error)}</div></div>`;
  const attr = chartable ? ` data-chart="${esc(it.name)}" role="button" tabindex="0" title="Open ${esc(it.name)} chart"` : "";
  return `<div class="tile${chartable ? " clickable" : ""}"${attr}><div class="name">${esc(it.name)}</div>
    <div class="val">${nf(it.last)}</div><div class="chg">${chg(it.pct, it.change)}</div>
    <div class="sub">${sub(it)}</div></div>`;
}

function renderSentiment(d) {
  $("sentiment").innerHTML = d.items.map((it) => tile(it, (x) => `${esc(x.source)} · ${esc(x.as_of ?? "")}`)).join("");
  const m = $("mood");
  m.className = "mood " + d.mood;
  m.textContent = `${d.mood} (${d.score > 0 ? "+" : ""}${d.score})`;
}

function renderIndices(d) {
  d.items.forEach((it) => window.Chart && Chart.note(it.name, { index: it.nse_name || "BSE" }));
  $("indices").innerHTML = d.items
    .map((it) => tile(it, (x) => (x.low != null ? `Day ${nf(x.low)} – ${nf(x.high)}` : `Yahoo Finance · ${esc(x.as_of ?? "")}`) +
      (x.advances != null ? ` · ${x.advances}▲ ${x.declines}▼` : ""), true))
    .join("");
}

// Diverging fill: grey midpoint, green for up, red for down, saturating at ±2%.
function heatColor(p) {
  const t = Math.min(1, Math.abs(p ?? 0) / 2);
  const mid = [0x38, 0x38, 0x38];
  const pole = p >= 0 ? [0x0a, 0x7d, 0x1c] : [0xb0, 0x35, 0x36];
  const c = mid.map((m, i) => Math.round(m + (pole[i] - m) * t));
  return `rgb(${c.join(",")})`;
}

function renderSectors(d) {
  $("sectors").innerHTML = d.items
    .map((s) => {
      const tip = `${s.nse_name}\nLast ${nf(s.last)}  Open ${nf(s.open)}\nDay ${nf(s.low)} – ${nf(s.high)}\nAdvances ${s.advances} · Declines ${s.declines}`;
      return `<div class="cell" style="background:${heatColor(s.pct)}" title="${esc(tip)}">
        <div class="n">${esc(s.name)}</div>
        <div class="p">${s.pct > 0 ? "▲ +" : s.pct < 0 ? "▼ " : ""}${nf(s.pct)}%</div>
        <div class="ad">${s.advances ?? "–"} up · ${s.declines ?? "–"} down</div></div>`;
    })
    .join("");
}

function renderEod(d) {
  $("eod-session").textContent = d.session ? `Session: ${d.session}` : "";
  table($("eod"),
    [{ t: "Stock", l: 1 }, "Close", "% Chg", "Day low", "Day high", "Volume", "Vol vs 20d avg", ""],
    d.items.map((r) => `<tr><td>${symCell(r, true)}</td><td>${nf(r.close)}</td><td>${chg(r.pct)}</td>
      <td>${nf(r.low)}</td><td>${nf(r.high)}</td><td>${vol(r.volume)}</td><td>${r.vol_x != null ? nf(r.vol_x, 1) + "×" : "–"}</td>
      <td>${chartBtn(r.symbol)}</td></tr>`),
    d.note || "No data");
}

function renderPicks(d) {
  $("picks-source").textContent = `Stock moves: ${d.source}`;
  if (!d.items.length) {
    $("picks").innerHTML = '<p class="empty">No sector is green right now.</p>';
    return;
  }
  $("picks").innerHTML = d.items
    .map((s) => `<div class="pick"><h4><span>${esc(s.sector)}</span>${chg(s.pct)}</h4>
      ${s.stocks.length
        ? "<ol>" + s.stocks.map((x) => { note({ ...x, sector: s.nse_name }); return `<li><a href="#" data-chart="${esc(x.symbol)}" title="${esc(x.index)}: open chart">${esc(x.symbol)}</a><span class="px${flash("pick:" + x.symbol, x.pct)}">${chg(x.pct)}</span></li>`; }).join("") + "</ol>"
        : '<p class="empty">No stock in this sector is up yet.</p>'}</div>`)
    .join("");
}

function renderMovers(d) {
  const rows = (list) => list.map((r) => `<tr><td>${symCell(r)}</td><td>${nf(r.prev_close)}</td><td>${nf(r.open)}</td><td>${chg(r.pct)}</td><td>${chartBtn(r.symbol)}</td></tr>`);
  const h = [{ t: "Stock", l: 1 }, "Prev close", "Open", "% Chg", ""];
  table($("gainers"), h, rows(d.gainers), "Pre-open data not available yet (from 09:08)");
  table($("losers"), h, rows(d.losers), "Pre-open data not available yet (from 09:08)");
}

// Brief green/red flash on a value that changed since the last refresh.
const prev = {};
function flash(key, v) {
  const old = prev[key];
  prev[key] = v;
  if (old == null || v == null || old === v) return "";
  return v > old ? " flash-up" : " flash-down";
}

let hotSyms = [];
function renderHot(d) {
  // Entry/exit/stop lines on the chart only for stocks that are hot right now.
  hotSyms.forEach((s) => window.Chart && Chart.note(s, { levels: null }));
  hotSyms = d.items.map((r) => r.symbol);
  d.items.forEach((r) => note(r, { levels: { entry: r.entry, exit: r.exit, stop: r.stop } }));
  table($("hot"),
    [{ t: "Stock / Index name", l: 1 }, "Current price", "Day's low", "Day's high", "Day's vol", "Avg vol (20d)",
     "52-wk high", "52-wk low", "Entry point", "Exit point", "Exp profit (₹10k)", ""],
    d.items.map((r) => `<tr><td>${symCell(r, true)}</td>
      <td class="px${flash("hot:" + r.symbol, r.price)}"><b>${nf(r.price)}</b><span class="tag">${chg(r.pct)}</span></td>
      <td>${nf(r.low)}</td><td>${nf(r.high)}</td>
      <td>${vol(r.volume)}<span class="tag">${nf(r.vol_x, 1)}× avg</span></td><td>${vol(r.avg_volume)}</td>
      <td>${nf(r.hi52)}</td><td>${nf(r.lo52)}</td>
      <td class="entry">${nf(r.entry)}</td>
      <td class="exit" title="Stop loss ${nf(r.stop)}">${nf(r.exit)}<span class="tag">SL ${nf(r.stop)}</span></td>
      <td>${r.qty > 0 ? `₹${nf(r.profit_10k)}<span class="tag">${r.qty} shares</span>` : '<span class="muted">–</span><span class="tag">1 share &gt; ₹10k</span>'}</td>
      <td>${chartBtn(r.symbol)}</td></tr>`),
    d.note || "No stock meets the hot-stock rules right now.");
}

// ----------------------------------------------------------------- polling

const BLOCKS = [
  { url: "/api/sentiment", sec: "sec-sentiment", render: renderSentiment, every: 60 },
  { url: "/api/indices", sec: "sec-indices", render: renderIndices, every: 3 },
  { url: "/api/sectors", sec: "sec-sectors", render: renderSectors, every: 3 },
  { url: "/api/eod", sec: "sec-eod", render: renderEod, every: 600 },
  { url: "/api/sector-picks", sec: "sec-picks", render: renderPicks, every: 3 },
  { url: "/api/opening-movers", sec: "sec-movers", render: renderMovers, every: 60 },
  { url: "/api/hot-stocks", sec: "sec-hot", render: renderHot, every: 3 },
];

async function load(b) {
  if (b.busy) return;  // never stack requests: skip a tick if the last one is still out
  b.busy = true;
  const section = $(b.sec);
  try {
    const r = await fetch(b.url);
    const d = await r.json();
    if (!d.ok) throw new Error(d.error || r.statusText);
    b.render(d);
    stamp(section, d);
  } catch (e) {
    stamp(section, null, e.message);
  } finally {
    b.busy = false;
  }
}

async function tickClock() {
  try {
    const c = await (await fetch("/api/clock")).json();
    $("clock").textContent = c.time;
    $("date").textContent = c.date + (c.market_open ? " · market open" : " · market closed");
    const keys = c.phases.map((p) => p.key);
    const nowIdx = c.phase === "closed" ? keys.length : keys.indexOf(c.phase);
    $("phases").innerHTML = c.phases
      .map((p, i) => `<li class="${i === nowIdx ? "now" : i < nowIdx ? "done" : ""}"><b>by ${p.until}</b>${esc(p.label)}</li>`)
      .join("");
    document.querySelectorAll(".block").forEach((s) => s.classList.toggle("active", s.dataset.phase === c.phase));
  } catch { /* server restarting; next tick retries */ }
}

BLOCKS.forEach((b) => {
  load(b);
  setInterval(() => { if (!document.hidden) load(b); }, b.every * 1000);
});
tickClock();
setInterval(tickClock, 1000);
