/* Market dashboard — renders docs/data/market.json and docs/data/flows.json. */
(function () {
  "use strict";
  const $ = (s) => document.querySelector(s);
  const inr = new Intl.NumberFormat("en-IN", { maximumFractionDigits: 2 });
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const pct = (v, d = 1) => (v == null ? "—" : (v > 0 ? "+" : "") + v.toFixed(d) + "%");
  const cls = (v) => (v == null ? "flat" : v > 0 ? "up" : v < 0 ? "down" : "flat");
  const QUAD = { Leading: "var(--up)", Weakening: "var(--warn)", Lagging: "var(--down)", Improving: "var(--accent)" };

  // theme (shared key with the IPO page)
  const THEME_KEY = "ipo-tracker:theme";
  const applyTheme = (t) => { document.documentElement.dataset.theme = t; localStorage.setItem(THEME_KEY, t); };
  applyTheme(localStorage.getItem(THEME_KEY) || (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light"));
  $("#themeBtn").addEventListener("click", () => applyTheme(document.documentElement.dataset.theme === "dark" ? "light" : "dark"));

  async function getJSON(url) {
    const r = await fetch(url, { cache: "no-store" });
    if (!r.ok) throw new Error(url + " " + r.status);
    return r.json();
  }

  function regime(m) {
    const rg = m.regime, b = m.benchmark;
    const tone = rg.verdict === "RISK-ON" ? "up" : rg.verdict === "RISK-OFF" ? "down" : "warn";
    $("#regime").innerHTML = `
      <div><div class="muted">${esc(b.symbol)} · ${esc(b.trend)} · ${esc(b.regime)}</div>
      <div class="verdict ${tone}">${esc(rg.verdict)}</div>
      <div>Bias <b>${esc(rg.bias)}</b> · Position size <b>${esc(rg.position_size)}</b> · Setups: ${esc(rg.preferred_setups.join(", "))}</div>
      ${rg.notes.length ? `<ul>${rg.notes.map((n) => `<li>${esc(n)}</li>`).join("")}</ul>` : ""}</div>`;
    const tile = (l, v, h = "") => `<div class="stat"><div class="label">${l}</div><div class="value">${v}</div><div class="hint">${h}</div></div>`;
    $("#stats").innerHTML = [
      tile("Last", inr.format(b.last), esc(b.symbol)),
      tile("1 Week", `<span class="${cls(b.ret_1w)}">${pct(b.ret_1w)}</span>`),
      tile("1 Month", `<span class="${cls(b.ret_1m)}">${pct(b.ret_1m)}</span>`),
      tile("3 Months", `<span class="${cls(b.ret_3m)}">${pct(b.ret_3m)}</span>`),
      tile("From 52W high", `<span class="${cls(b.from_52w_high_pct)}">${pct(b.from_52w_high_pct)}</span>`),
      tile("ADX", b.adx == null ? "—" : b.adx.toFixed(0), b.adx >= 25 ? "trending" : "weak / range"),
    ].join("");
  }

  function bar(label, v) {
    if (v == null) return "";
    const col = v >= 60 ? "var(--up)" : v >= 40 ? "var(--warn)" : "var(--down)";
    return `<div class="hbar"><span class="muted">${label}</span><div class="track"><div style="width:${Math.max(0, Math.min(100, v))}%;background:${col}"></div></div><b>${v.toFixed(0)}%</b></div>`;
  }

  function breadth(br) {
    if (!br || !br.count) { $("#breadth").innerHTML = '<p class="muted">Watchlist data नहीं।</p>'; return; }
    $("#breadthCount").textContent = `(${br.count} stocks)`;
    $("#breadth").innerHTML = bar("Advancers", (br.advancers / br.count) * 100) + bar("Above EMA20", br.pct_above_ema20) +
      bar("Above EMA50", br.pct_above_ema50) +
      `<p class="muted">20-day highs ${br.new_highs_20} · lows ${br.new_lows_20} → <b class="txt">${esc(br.mood)}</b></p>`;
  }

  function rrg(sectors) {
    if (!sectors.length) { $("#rrg").innerHTML = '<p class="muted">Sector data नहीं।</p>'; return; }
    const W = 900, H = 460, P = 34;
    const vals = sectors.flatMap((s) => [s.rs_ratio, s.rs_momentum]);
    const span = Math.max(2, Math.max(...vals.map((v) => Math.abs(v - 100))) * 1.35);
    const lo = 100 - span, hi = 100 + span;
    const X = (v) => P + ((v - lo) / (hi - lo)) * (W - 2 * P);
    const Y = (v) => H - P - ((v - lo) / (hi - lo)) * (H - 2 * P);
    const cx = X(100), cy = Y(100);
    let svg = `<svg viewBox="0 0 ${W} ${H}" class="rrg" role="img" aria-label="Sector rotation graph"><defs><clipPath id="c"><rect x="${P}" y="${P}" width="${W - 2 * P}" height="${H - 2 * P}"/></clipPath></defs>`;
    [["Improving", P, P, cx - P, cy - P], ["Leading", cx, P, W - P - cx, cy - P], ["Lagging", P, cy, cx - P, H - P - cy], ["Weakening", cx, cy, W - P - cx, H - P - cy]]
      .forEach(([n, x, y, w, h]) => {
        const left = n === "Improving" || n === "Lagging", top = n === "Improving" || n === "Leading";
        svg += `<rect x="${x}" y="${y}" width="${w}" height="${h}" fill="${QUAD[n]}" opacity=".07"/>` +
          `<text x="${left ? x + 8 : x + w - 8}" y="${top ? y + 18 : y + h - 8}" text-anchor="${left ? "start" : "end"}" fill="${QUAD[n]}" font-size="13" font-weight="700">${n}</text>`;
      });
    svg += `<line x1="${cx}" x2="${cx}" y1="${P}" y2="${H - P}" stroke="var(--border)"/><line x1="${P}" x2="${W - P}" y1="${cy}" y2="${cy}" stroke="var(--border)"/>`;
    svg += `<g clip-path="url(#c)">`;
    sectors.forEach((s) => {
      const pts = [...(s.tail || []).slice(-3), [s.rs_ratio, s.rs_momentum]];
      if (pts.length > 1) svg += `<polyline points="${pts.map(([a, b]) => `${X(a)},${Y(b)}`).join(" ")}" fill="none" stroke="${QUAD[s.quadrant]}" stroke-width="1.2" opacity=".4"/>`;
    });
    svg += `</g>`;
    const boxes = [];
    const dots = sectors.map((s) => [X(s.rs_ratio), Y(s.rs_momentum)]);
    const free = (x, y, w, h) => x >= P && x + w <= W - P && y >= P && y + h <= H - P &&
      !boxes.some(([bx, by, bw, bh]) => !(x + w < bx || bx + bw < x || y + h < by || by + bh < y)) &&
      !dots.some(([dx, dy]) => dx > x - 6 && dx < x + w + 6 && dy > y - 6 && dy < y + h + 6);
    sectors.forEach((s, i) => {
      const [x, y] = dots[i], w = s.sector.length * 7 + 4, h = 14;
      const spot = [[11, -7], [-11 - w, -7], [-w / 2, -24], [-w / 2, 10], [11, -20], [11, 6]].map(([dx, dy]) => [x + dx, y + dy]).find(([a, b]) => free(a, b, w, h)) || [x + 11, y - 7];
      boxes.push([spot[0], spot[1], w, h]);
      svg += `<circle cx="${x}" cy="${y}" r="7" fill="${QUAD[s.quadrant]}" stroke="var(--surface)" stroke-width="2"><title>${esc(s.sector)}: RS ${s.rs_ratio} · Mom ${s.rs_momentum}</title></circle>` +
        `<text x="${spot[0] + 2}" y="${spot[1] + 11}" fill="var(--text)" font-size="12">${esc(s.sector)}</text>`;
    });
    svg += `<text x="${W / 2}" y="${H - 8}" text-anchor="middle" fill="var(--muted)" font-size="11">RS-Ratio (strength vs benchmark) →</text></svg>`;
    $("#rrg").innerHTML = svg;
    $("#sectorTable").innerHTML = `<thead><tr><th>Sector</th><th>Quadrant</th><th class="num">RS</th><th class="num">Mom</th><th class="num">1M</th><th>Trend</th></tr></thead><tbody>` +
      sectors.map((s) => `<tr><td><b>${esc(s.sector)}</b></td><td style="color:${QUAD[s.quadrant]};font-weight:600">${esc(s.quadrant)}</td><td class="num">${s.rs_ratio.toFixed(1)}</td>` +
        `<td class="num">${s.rs_momentum.toFixed(1)}</td><td class="num ${cls(s.ret_1m)}">${pct(s.ret_1m)}</td><td>${esc(s.trend)}</td></tr>`).join("") + "</tbody>";
  }

  function leaders(rows) {
    $("#leaders").innerHTML = `<thead><tr><th>Stock</th><th>Trend</th><th class="num">1M</th><th class="num">3M</th><th class="num">52WH</th><th>RS</th></tr></thead><tbody>` +
      (rows.map((r) => `<tr><td><b>${esc(r.symbol)}</b></td><td>${esc(r.trend)}</td><td class="num ${cls(r.ret_1m)}">${pct(r.ret_1m)}</td>` +
        `<td class="num ${cls(r.ret_3m)}">${pct(r.ret_3m)}</td><td class="num">${pct(r.from_52w_high, 0)}</td>` +
        `<td style="color:${QUAD[r.quadrant] || "var(--muted)"}">${esc(r.quadrant || "—")}</td></tr>`).join("") || '<tr><td colspan="6" class="muted">—</td></tr>') + "</tbody>";
  }

  function buzz(rows) {
    const tag = (a) => `<span class="pill ${a === "EXTREME" ? "closed" : a === "HIGH" ? "open" : a === "BUILDING" ? "upcoming" : "listed"}">${esc(a)}</span>`;
    $("#buzz").innerHTML = `<thead><tr><th>Stock</th><th class="num">RVOL</th><th class="num">RVOL 5D</th><th class="num">Chg</th><th>Attention</th></tr></thead><tbody>` +
      (rows.map((r) => `<tr><td><b>${esc(r.symbol)}</b></td><td class="num">${r.rvol.toFixed(2)}×</td><td class="num">${r.rvol_5.toFixed(2)}×</td>` +
        `<td class="num ${cls(r.change_pct)}">${pct(r.change_pct, 2)}</td><td>${tag(r.attention)}</td></tr>`).join("") || '<tr><td colspan="5" class="muted">—</td></tr>') + "</tbody>";
  }

  function flows(f) {
    const rows = (f.fii_dii || []).slice(-20);
    if (!rows.length) { $("#flows").innerHTML = '<p class="muted">Data नहीं — <code>python -m tradebrain flows fetch</code></p>'; return; }
    const W = 520, H = 200, P = 26, max = Math.max(...rows.flatMap((r) => [Math.abs(r.fii_net), Math.abs(r.dii_net)]), 1);
    const bw = (W - 2 * P) / rows.length, mid = H / 2, sc = (v) => (v / max) * (H / 2 - P);
    let svg = `<svg viewBox="0 0 ${W} ${H}" class="flows" role="img" aria-label="FII DII net flows"><line x1="${P}" x2="${W - P}" y1="${mid}" y2="${mid}" stroke="var(--border)"/>`;
    rows.forEach((r, i) => {
      const x = P + i * bw;
      [[r.fii_net, "var(--accent)", 0], [r.dii_net, "var(--warn)", bw * 0.42]].forEach(([v, c, off]) => {
        const h = Math.abs(sc(v));
        svg += `<rect x="${x + off + bw * 0.08}" y="${v >= 0 ? mid - h : mid}" width="${bw * 0.36}" height="${Math.max(1, h)}" fill="${c}"><title>${esc(r.date)}: ${v >= 0 ? "+" : ""}${inr.format(v)} cr</title></rect>`;
      });
    });
    svg += `<text x="${P}" y="14" fill="var(--accent)" font-size="11" font-weight="700">■ FII</text><text x="${P + 50}" y="14" fill="var(--warn)" font-size="11" font-weight="700">■ DII</text>`;
    svg += `<text x="${W - P}" y="${H - 4}" text-anchor="end" fill="var(--muted)" font-size="10">${esc(rows[0].date)} → ${esc(rows.at(-1).date)}</text></svg>`;
    const sum = (k, n) => rows.slice(-n).reduce((s, r) => s + (r[k] || 0), 0);
    const last = rows.at(-1);
    $("#flows").innerHTML = (f.demo ? '<p class="muted">⚠ demo flows</p>' : "") + svg +
      `<p>Last (${esc(last.date)}): FII <b class="${cls(last.fii_net)}">${inr.format(last.fii_net)}</b> · DII <b class="${cls(last.dii_net)}">${inr.format(last.dii_net)}</b><br>` +
      `5D: FII <b class="${cls(sum("fii_net", 5))}">${inr.format(sum("fii_net", 5))}</b> · DII <b class="${cls(sum("dii_net", 5))}">${inr.format(sum("dii_net", 5))}</b></p>`;
  }

  (async function init() {
    try {
      const m = await getJSON("data/market.json");
      $("#demoBanner").hidden = !m.demo;
      regime(m); breadth(m.breadth); rrg(m.sectors || []); leaders(m.leaders || []); buzz(m.buzz || []);
      $("#generated").textContent = `Updated: ${m.generatedAt}.`;
    } catch (e) {
      $("#regime").innerHTML = `<p>⚠ market.json load नहीं हुआ (${esc(e.message)}). <code>python -m tradebrain publish</code> चलाएँ और site को web server से खोलें।</p>`;
    }
    try { flows(await getJSON("data/flows.json")); } catch (e) { flows({}); }
  })();
})();
