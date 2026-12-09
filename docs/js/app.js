/* IPO GMP Tracker — plain JS, no build step. */
(function () {
  "use strict";

  const STORE_KEY = "ipo-tracker:data:v1";
  const THEME_KEY = "ipo-tracker:theme";
  const DATA_URL = "data/ipos.json";

  const state = {
    data: { updatedAt: null, demo: false, ipos: [] },
    fileData: null,
    status: "all",
    type: "all",
    query: "",
    sort: "date",
  };

  // ---------- helpers ----------
  const $ = (sel, root = document) => root.querySelector(sel);
  const inr = new Intl.NumberFormat("en-IN", { maximumFractionDigits: 2 });
  const money = (n) => (n == null || isNaN(n) ? "—" : "₹" + inr.format(n));
  const num = (v) => (v === "" || v == null || isNaN(Number(v)) ? null : Number(v));

  function esc(s) {
    return String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  }

  // ---------- data hygiene ----------
  // ipos.json is written from web research and users can import any JSON, so every field is coerced to the
  // type the renderer expects: numbers become numbers or null, dates must look like YYYY-MM-DD, text stays text.
  const NUM_FIELDS = ["priceLow", "priceHigh", "lotSize", "minLots", "issueSizeCr", "gmp", "listingPrice"];
  const DATE_FIELDS = ["openDate", "closeDate", "allotmentDate", "listingDate"];
  const isDate = (s) => typeof s === "string" && /^\d{4}-\d{2}-\d{2}$/.test(s);
  const finite = (v) => (v === "" || v == null || !Number.isFinite(Number(v)) ? null : Number(v));
  function cleanIpo(raw) {
    const o = raw && typeof raw === "object" ? raw : {};
    const ipo = {
      ...o,
      id: String(o.id ?? "").slice(0, 120),
      name: String(o.name ?? "").slice(0, 200),
      type: o.type === "SME" ? "SME" : "Mainboard",
      exchange: String(o.exchange ?? "").slice(0, 60),
    };
    NUM_FIELDS.forEach((k) => (ipo[k] = finite(o[k])));
    DATE_FIELDS.forEach((k) => (ipo[k] = isDate(o[k]) ? o[k] : null));
    ipo.priceHigh = ipo.priceHigh ?? ipo.priceLow ?? 0;
    ipo.lotSize = ipo.lotSize ?? 1;
    const s = o.subscription && typeof o.subscription === "object" ? o.subscription : null;
    ipo.subscription = s ? Object.fromEntries(["qib", "nii", "retail", "total"].map((k) => [k, finite(s[k])])) : null;
    ipo.gmpHistory = (Array.isArray(o.gmpHistory) ? o.gmpHistory : [])
      .filter((h) => h && isDate(h.date) && finite(h.gmp) != null)
      .map((h) => ({ date: h.date, gmp: finite(h.gmp) }));
    return ipo;
  }
  function cleanData(d) {
    const o = d && typeof d === "object" ? d : {};
    return {
      ...o,
      updatedAt: isDate(o.updatedAt) ? o.updatedAt : null,
      demo: !!o.demo,
      ipos: (Array.isArray(o.ipos) ? o.ipos : []).map(cleanIpo).filter((i) => i.id && i.name && i.openDate),
    };
  }

  function todayStr() {
    const d = new Date();
    return d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0") + "-" + String(d.getDate()).padStart(2, "0");
  }

  function fmtDate(s) {
    if (!s) return "—";
    const [y, m, d] = s.split("-").map(Number);
    return new Date(y, m - 1, d).toLocaleDateString("en-IN", { day: "numeric", month: "short" });
  }

  function statusOf(ipo, today = todayStr()) {
    if (ipo.openDate && today < ipo.openDate) return "upcoming";
    if (ipo.closeDate && today <= ipo.closeDate) return "open";
    if (ipo.listingDate && today >= ipo.listingDate) return "listed";
    if (ipo.listingPrice != null) return "listed";
    return "closed";
  }

  const STATUS_LABEL = { open: "Open", upcoming: "Upcoming", closed: "Closed", listed: "Listed" };

  function metrics(ipo) {
    const price = ipo.priceHigh;
    const gmp = ipo.gmp ?? null;
    const estListing = gmp == null ? null : price + gmp;
    const estGainPct = gmp == null || !price ? null : (gmp / price) * 100;
    const actualGainPct = ipo.listingPrice == null || !price ? null : ((ipo.listingPrice - price) / price) * 100;
    const minLots = ipo.minLots || 1;
    const minInvest = price * ipo.lotSize * minLots;
    return { price, gmp, estListing, estGainPct, actualGainPct, minLots, minInvest };
  }

  function signClass(v) {
    if (v == null) return "flat";
    return v > 0 ? "up" : v < 0 ? "down" : "flat";
  }

  function pct(v) {
    if (v == null) return "—";
    return (v > 0 ? "+" : "") + v.toFixed(1) + "%";
  }

  // ---------- data ----------
  async function loadData() {
    let fileData = null;
    try {
      const res = await fetch(DATA_URL, { cache: "no-store" });
      if (!res.ok) throw new Error("HTTP " + res.status);
      fileData = cleanData(await res.json());
    } catch (err) {
      console.warn("Could not load " + DATA_URL, err);
      fileData = { updatedAt: null, demo: false, ipos: [], loadError: true };
    }
    state.fileData = fileData;

    const saved = localStorage.getItem(STORE_KEY);
    if (saved) {
      try {
        state.data = cleanData(JSON.parse(saved));
        state.data.local = true;
        return;
      } catch (_) {
        localStorage.removeItem(STORE_KEY);
      }
    }
    state.data = structuredClone(fileData);
  }

  function persist() {
    state.data.updatedAt = todayStr();
    state.data.demo = false;
    localStorage.setItem(STORE_KEY, JSON.stringify(state.data));
    state.data.local = true;
  }

  // ---------- rendering ----------
  function filtered() {
    const today = todayStr();
    const q = state.query.trim().toLowerCase();
    let list = state.data.ipos.map((ipo) => ({ ipo, status: statusOf(ipo, today), m: metrics(ipo) }));
    if (state.status !== "all") list = list.filter((x) => x.status === state.status);
    if (state.type !== "all") list = list.filter((x) => x.ipo.type === state.type);
    if (q) list = list.filter((x) => x.ipo.name.toLowerCase().includes(q) || (x.ipo.exchange || "").toLowerCase().includes(q));

    const order = { open: 0, upcoming: 1, closed: 2, listed: 3 };
    const by = {
      date: (a, b) => order[a.status] - order[b.status] || (a.status === "listed" ? b.ipo.openDate.localeCompare(a.ipo.openDate) : a.ipo.openDate.localeCompare(b.ipo.openDate)),
      gain: (a, b) => (b.m.estGainPct ?? -Infinity) - (a.m.estGainPct ?? -Infinity),
      gmp: (a, b) => (b.m.gmp ?? -Infinity) - (a.m.gmp ?? -Infinity),
      sub: (a, b) => (b.ipo.subscription?.total ?? -1) - (a.ipo.subscription?.total ?? -1),
      size: (a, b) => (b.ipo.issueSizeCr ?? 0) - (a.ipo.issueSizeCr ?? 0),
    };
    return list.sort(by[state.sort] || by.date);
  }

  function renderStats() {
    const today = todayStr();
    const all = state.data.ipos.map((ipo) => ({ ipo, status: statusOf(ipo, today), m: metrics(ipo) }));
    const count = (s) => all.filter((x) => x.status === s).length;
    const live = all.filter((x) => x.status === "open" || x.status === "upcoming");
    const best = live.filter((x) => x.m.estGainPct != null).sort((a, b) => b.m.estGainPct - a.m.estGainPct)[0];
    const listed = all.filter((x) => x.m.actualGainPct != null);
    const avgListing = listed.length ? listed.reduce((s, x) => s + x.m.actualGainPct, 0) / listed.length : null;

    $("#stats").innerHTML = [
      stat("अभी Open", count("open"), "subscription चालू"),
      stat("Upcoming", count("upcoming"), "जल्द खुलेंगे"),
      stat("Top est. gain", best ? `<span class="${signClass(best.m.estGainPct)}">${pct(best.m.estGainPct)}</span>` : "—", best ? esc(best.ipo.name) : "GMP data नहीं"),
      stat("Avg listing gain", avgListing == null ? "—" : `<span class="${signClass(avgListing)}">${pct(avgListing)}</span>`, `${listed.length} listed IPOs पर`),
    ].join("");

    // tab counts
    document.querySelectorAll(".tab").forEach((t) => {
      const s = t.dataset.status;
      const c = s === "all" ? all.length : count(s);
      t.innerHTML = `${t.dataset.label || t.textContent}<span class="count">${c}</span>`;
    });
  }

  function stat(label, value, hint) {
    return `<div class="stat"><div class="label">${label}</div><div class="value">${value}</div><div class="hint">${hint}</div></div>`;
  }

  function renderTable() {
    const rows = filtered();
    $("#ipoBody").innerHTML = rows
      .map(({ ipo, status, m }) => {
        const gainCell =
          status === "listed" && m.actualGainPct != null
            ? `<span class="${signClass(m.actualGainPct)}" title="Actual listing gain">${pct(m.actualGainPct)} ✓</span>`
            : `<span class="${signClass(m.estGainPct)}">${pct(m.estGainPct)}</span>`;
        const listingCell =
          status === "listed" && ipo.listingPrice != null ? `${money(ipo.listingPrice)} <small class="muted">actual</small>` : money(m.estListing);
        const sub = ipo.subscription?.total;
        return `<tr data-id="${esc(ipo.id)}" tabindex="0">
          <td class="name-cell"><div class="name">${esc(ipo.name)}${ipo.type === "SME" ? '<span class="pill sme">SME</span>' : ""}</div>
            <div class="meta">${esc(ipo.exchange || "")}${ipo.issueSizeCr ? " · ₹" + inr.format(ipo.issueSizeCr) + " Cr" : ""} · Lot ${inr.format(ipo.lotSize)}</div></td>
          <td><span class="pill ${status}">${STATUS_LABEL[status]}</span></td>
          <td class="num">${money(ipo.priceLow)}–${inr.format(ipo.priceHigh)}</td>
          <td class="num ${signClass(m.gmp)}">${m.gmp == null ? "—" : money(m.gmp)}</td>
          <td class="num">${listingCell}</td>
          <td class="num">${gainCell}</td>
          <td class="num">${sub == null ? "—" : inr.format(sub) + "x"}</td>
          <td>${fmtDate(ipo.openDate)} – ${fmtDate(ipo.closeDate)}<div class="meta muted">Listing ${fmtDate(ipo.listingDate)}</div></td>
        </tr>`;
      })
      .join("");
    $("#empty").hidden = rows.length > 0;
  }

  function renderMeta() {
    const d = state.data;
    $("#demoBanner").hidden = !d.demo;
    let txt = d.updatedAt ? ` Data updated: ${fmtDate(d.updatedAt)} ${d.updatedAt.slice(0, 4)}.` : "";
    if (d.local) txt += " (आपके browser में edited data)";
    if (state.fileData?.loadError && !d.local) txt += ` ⚠ ${DATA_URL} load नहीं हुआ — site को किसी web server से खोलें।`;
    $("#updatedAt").textContent = txt;
  }

  function render() {
    renderStats();
    renderTable();
    renderMeta();
  }

  // ---------- detail modal ----------
  function sparkline(history) {
    if (!history || history.length < 2) return '<p class="muted">GMP trend के लिए कम से कम 2 entries चाहिए।</p>';
    const W = 560, H = 90, P = 10;
    const vals = history.map((h) => h.gmp);
    let min = Math.min(...vals), max = Math.max(...vals);
    if (min === max) { min -= 1; max += 1; }
    const padV = (max - min) * 0.1; min -= padV; max += padV;
    const x = (i) => P + (i * (W - 2 * P)) / (history.length - 1);
    const y = (v) => H - P - ((v - min) * (H - 2 * P)) / (max - min || 1);
    const pts = history.map((h, i) => `${x(i).toFixed(1)},${y(h.gmp).toFixed(1)}`).join(" ");
    const dots = history
      .map((h, i) => `<circle cx="${x(i).toFixed(1)}" cy="${y(h.gmp).toFixed(1)}" r="3.5" fill="var(--accent)"><title>${fmtDate(h.date)}: ₹${h.gmp}</title></circle>`)
      .join("");
    const zero = min < 0 && max > 0 ? `<line x1="${P}" x2="${W - P}" y1="${y(0)}" y2="${y(0)}" stroke="var(--border)" stroke-dasharray="4 4"/>` : "";
    const labels = `<div class="muted" style="display:flex;justify-content:space-between;font-size:.75rem">
      <span>${fmtDate(history[0].date)}: ₹${history[0].gmp}</span><span>${fmtDate(history.at(-1).date)}: ₹${history.at(-1).gmp}</span></div>`;
    return `<div class="spark-wrap"><svg class="spark" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" role="img" aria-label="GMP trend">
      ${zero}<polyline points="${pts}" fill="none" stroke="var(--accent)" stroke-width="2.5" vector-effect="non-scaling-stroke"/>${dots}</svg>${labels}</div>`;
  }

  function openDetail(id) {
    const ipo = state.data.ipos.find((i) => i.id === id);
    if (!ipo) return;
    const status = statusOf(ipo);
    const m = metrics(ipo);
    const today = todayStr();
    const steps = [
      ["Open", ipo.openDate],
      ["Close", ipo.closeDate],
      ["Allotment", ipo.allotmentDate],
      ["Listing", ipo.listingDate],
    ];
    const s = ipo.subscription;
    const maxSub = s ? Math.max(s.qib || 0, s.nii || 0, s.retail || 0, s.total || 0, 1) : 1;
    const subRow = (k, v) =>
      `<div class="sub-row"><span>${k}</span><div class="sub-track"><div class="sub-fill" style="width:${Math.min(100, ((v || 0) / maxSub) * 100)}%"></div></div><span class="num">${v == null ? "—" : inr.format(v) + "x"}</span></div>`;

    $("#detailBody").innerHTML = `
      <h2>${esc(ipo.name)}</h2>
      <div><span class="pill ${status}">${STATUS_LABEL[status]}</span> <span class="muted">${esc(ipo.type)} · ${esc(ipo.exchange || "")}</span></div>
      <div class="kv">
        <div><div class="k">Price band</div><div class="v">${money(ipo.priceLow)} – ${money(ipo.priceHigh)}</div></div>
        <div><div class="k">Lot size</div><div class="v">${inr.format(ipo.lotSize)} shares</div></div>
        <div><div class="k">Min investment (${m.minLots} lot)</div><div class="v">${money(m.minInvest)}</div></div>
        <div><div class="k">Issue size</div><div class="v">${ipo.issueSizeCr ? "₹" + inr.format(ipo.issueSizeCr) + " Cr" : "—"}</div></div>
        <div><div class="k">GMP</div><div class="v ${signClass(m.gmp)}">${m.gmp == null ? "—" : money(m.gmp)}</div></div>
        <div><div class="k">Est. listing</div><div class="v">${money(m.estListing)} <span class="${signClass(m.estGainPct)}">${pct(m.estGainPct)}</span></div></div>
        ${ipo.listingPrice != null ? `<div><div class="k">Actual listing</div><div class="v">${money(ipo.listingPrice)} <span class="${signClass(m.actualGainPct)}">${pct(m.actualGainPct)}</span></div></div>` : ""}
      </div>

      <div class="timeline">${steps
        .map(([label, d]) => `<div class="step ${d && d <= today ? "done" : ""}"><div class="bar"></div>${label}<br>${fmtDate(d)}</div>`)
        .join("")}</div>

      <h3>Subscription</h3>
      ${s ? `<div class="sub-bars">${subRow("QIB", s.qib)}${subRow("NII", s.nii)}${subRow("Retail", s.retail)}${subRow("Total", s.total)}</div>` : '<p class="muted">अभी subscription data नहीं है।</p>'}

      <h3>GMP trend</h3>
      ${sparkline(ipo.gmpHistory)}

      <h3>Profit calculator</h3>
      <div class="calc">
        <div class="calc-row">
          <label>Lots <input id="calcLots" type="number" min="${m.minLots}" value="${m.minLots}" /></label>
          <label>Expected listing price ₹ <input id="calcPrice" type="number" step="0.05" value="${ipo.listingPrice ?? m.estListing ?? ipo.priceHigh}" /></label>
        </div>
        <div class="calc-out" id="calcOut"></div>
      </div>
    `;

    const update = () => {
      const lots = Math.max(1, Math.floor(num($("#calcLots").value) || 1));
      const lp = num($("#calcPrice").value) ?? ipo.priceHigh;
      const shares = lots * ipo.lotSize;
      const invest = shares * ipo.priceHigh;
      const pl = shares * (lp - ipo.priceHigh);
      $("#calcOut").innerHTML = `
        <div><div class="muted">Shares</div><b>${inr.format(shares)}</b></div>
        <div><div class="muted">Investment</div><b>${money(invest)}</b></div>
        <div><div class="muted">Listing value</div><b>${money(shares * lp)}</b></div>
        <div><div class="muted">Profit / Loss</div><b class="${signClass(pl)}">${pl >= 0 ? "+" : "−"}${money(Math.abs(pl))}</b></div>`;
    };
    $("#calcLots").addEventListener("input", update);
    $("#calcPrice").addEventListener("input", update);
    update();

    $("#detail").showModal();
  }

  // ---------- manage modal ----------
  function renderManageList() {
    $("#manageList").innerHTML = state.data.ipos
      .map(
        (ipo) => `<li><span>${esc(ipo.name)} <small class="muted">${STATUS_LABEL[statusOf(ipo)]} · GMP ${ipo.gmp ?? "—"}</small></span>
        <span class="acts"><button class="btn small" data-edit="${esc(ipo.id)}" type="button">Edit</button>
        <button class="btn small danger" data-del="${esc(ipo.id)}" type="button">Delete</button></span></li>`
      )
      .join("") || '<li class="muted">कोई IPO नहीं</li>';
  }

  function fillForm(ipo) {
    const f = $("#ipoForm");
    f.reset();
    if (!ipo) {
      f.id.value = "";
      $("#saveBtn").textContent = "Save IPO";
      return;
    }
    const fields = ["id", "name", "type", "exchange", "priceLow", "priceHigh", "lotSize", "minLots", "issueSizeCr", "openDate", "closeDate", "allotmentDate", "listingDate", "gmp", "listingPrice"];
    fields.forEach((k) => (f[k].value = ipo[k] ?? ""));
    const s = ipo.subscription || {};
    ["qib", "nii", "retail", "total"].forEach((k) => (f[k].value = s[k] ?? ""));
    $("#saveBtn").textContent = "Update IPO";
    f.name.focus();
  }

  function slug(s) {
    return s.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || "ipo";
  }

  function onSave(e) {
    e.preventDefault();
    const f = e.target;
    const g = (k) => f[k].value.trim();
    if (g("closeDate") < g("openDate")) {
      alert("Close date, open date से पहले नहीं हो सकती।");
      return;
    }
    if (num(g("priceHigh")) < num(g("priceLow"))) {
      alert("Price high, price low से कम नहीं हो सकता।");
      return;
    }
    const existing = state.data.ipos.find((i) => i.id === g("id"));
    let id = existing ? existing.id : slug(g("name"));
    while (!existing && state.data.ipos.some((i) => i.id === id)) id += "-1";

    const subVals = ["qib", "nii", "retail", "total"].map((k) => [k, num(g(k))]);
    const subscription = subVals.some(([, v]) => v != null) ? Object.fromEntries(subVals) : null;
    const gmp = num(g("gmp"));

    const ipo = {
      ...(existing || {}),
      id,
      name: g("name"),
      type: g("type"),
      exchange: g("exchange"),
      priceLow: num(g("priceLow")),
      priceHigh: num(g("priceHigh")),
      lotSize: num(g("lotSize")),
      minLots: num(g("minLots")) || 1,
      issueSizeCr: num(g("issueSizeCr")),
      openDate: g("openDate"),
      closeDate: g("closeDate"),
      allotmentDate: g("allotmentDate") || null,
      listingDate: g("listingDate") || null,
      gmp,
      subscription,
      listingPrice: num(g("listingPrice")),
    };

    // Record today's GMP in history when it changes.
    const history = [...(existing?.gmpHistory || [])];
    if (gmp != null) {
      const t = todayStr();
      const last = history.at(-1);
      if (last && last.date === t) last.gmp = gmp;
      else if (!last || last.gmp !== gmp) history.push({ date: t, gmp });
    }
    ipo.gmpHistory = history;

    if (existing) Object.assign(existing, ipo);
    else state.data.ipos.push(ipo);

    persist();
    fillForm(null);
    renderManageList();
    render();
  }

  function exportJson() {
    const { local, loadError, ...clean } = state.data;
    const blob = new Blob([JSON.stringify(clean, null, 2) + "\n"], { type: "application/json" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "ipos.json";
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  }

  function importJson(file) {
    const reader = new FileReader();
    reader.onload = () => {
      try {
        const parsed = JSON.parse(reader.result);
        if (!Array.isArray(parsed.ipos)) throw new Error("'ipos' array नहीं मिला");
        state.data = cleanData(parsed);
        persist();
        renderManageList();
        render();
      } catch (err) {
        alert("Import failed: " + err.message);
      }
    };
    reader.readAsText(file);
  }

  // ---------- theme ----------
  function applyTheme(t) {
    document.documentElement.dataset.theme = t;
    localStorage.setItem(THEME_KEY, t);
  }

  // ---------- wire up ----------
  function bind() {
    document.querySelectorAll(".tab").forEach((t) => (t.dataset.label = t.textContent));
    $("#tabs").addEventListener("click", (e) => {
      const t = e.target.closest(".tab");
      if (!t) return;
      document.querySelectorAll(".tab").forEach((x) => x.classList.toggle("active", x === t));
      state.status = t.dataset.status;
      renderTable();
    });
    $("#search").addEventListener("input", (e) => ((state.query = e.target.value), renderTable()));
    $("#typeFilter").addEventListener("change", (e) => ((state.type = e.target.value), renderTable()));
    $("#sortBy").addEventListener("change", (e) => ((state.sort = e.target.value), renderTable()));

    const body = $("#ipoBody");
    body.addEventListener("click", (e) => {
      const tr = e.target.closest("tr[data-id]");
      if (tr) openDetail(tr.dataset.id);
    });
    body.addEventListener("keydown", (e) => {
      const tr = e.target.closest("tr[data-id]");
      if (tr && (e.key === "Enter" || e.key === " ")) {
        e.preventDefault();
        openDetail(tr.dataset.id);
      }
    });

    $("#manageBtn").addEventListener("click", () => {
      fillForm(null);
      renderManageList();
      $("#manage").showModal();
    });
    $("#ipoForm").addEventListener("submit", onSave);
    $("#clearForm").addEventListener("click", () => fillForm(null));
    $("#manageList").addEventListener("click", (e) => {
      const edit = e.target.closest("[data-edit]");
      const del = e.target.closest("[data-del]");
      if (edit) fillForm(state.data.ipos.find((i) => i.id === edit.dataset.edit));
      if (del) {
        const ipo = state.data.ipos.find((i) => i.id === del.dataset.del);
        if (ipo && confirm(`"${ipo.name}" delete करें?`)) {
          state.data.ipos = state.data.ipos.filter((i) => i !== ipo);
          persist();
          renderManageList();
          render();
        }
      }
    });
    $("#exportBtn").addEventListener("click", exportJson);
    $("#importFile").addEventListener("change", (e) => {
      if (e.target.files[0]) importJson(e.target.files[0]);
      e.target.value = "";
    });
    $("#resetBtn").addEventListener("click", () => {
      if (!confirm("Browser का edited data हटाकर file वाला data load करें?")) return;
      localStorage.removeItem(STORE_KEY);
      state.data = structuredClone(state.fileData);
      renderManageList();
      render();
    });

    $("#themeBtn").addEventListener("click", () =>
      applyTheme(document.documentElement.dataset.theme === "dark" ? "light" : "dark")
    );
  }

  async function init() {
    const savedTheme = localStorage.getItem(THEME_KEY);
    applyTheme(savedTheme || (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light"));
    bind();
    await loadData();
    render();
  }

  // Expose pure helpers for tests (Node) without affecting the browser.
  if (typeof module !== "undefined" && module.exports) {
    module.exports = { statusOf, metrics, cleanData };
  } else {
    document.addEventListener("DOMContentLoaded", init);
  }
})();
