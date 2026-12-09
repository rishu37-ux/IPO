/* Agents council page — renders docs/data/agents.json (written by `python -m tradebrain agents publish`). */
(function () {
  "use strict";
  const $ = (s) => document.querySelector(s);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const pct = (v, d = 1) => (v == null ? "—" : (v > 0 ? "+" : "") + Number(v).toFixed(d) + "%");
  const num = (v, d = 2) => (v == null ? "—" : Number(v).toLocaleString("en-IN", { maximumFractionDigits: d }));
  const tone = (v) => (v == null ? "" : v > 0.05 ? "up" : v < -0.05 ? "down" : "flat");
  const ACTION_CLS = { BUY: "open", APPLY: "open", "APPLY (small)": "open", WATCH: "upcoming", "LISTING PLAN": "upcoming", WAIT: "listed", SKIP: "closed", AVOID: "closed" };
  const REL_COLOR = { feeds: "var(--accent)", confirms: "var(--up)", challenges: "var(--warn)", vetoes: "var(--down)", advises: "#8b5cf6", peer: "var(--border)" };

  const THEME_KEY = "ipo-tracker:theme";
  const applyTheme = (t) => { document.documentElement.dataset.theme = t; localStorage.setItem(THEME_KEY, t); };
  applyTheme(localStorage.getItem(THEME_KEY) || (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light"));
  $("#themeBtn").addEventListener("click", () => applyTheme(document.documentElement.dataset.theme === "dark" ? "light" : "dark"));

  let D = null, AG = {}, selected = "chief";
  const hiddenRel = new Set(["peer"]);

  function meter(v) {
    const w = Math.min(50, Math.abs(v) * 50);
    const left = v >= 0 ? 50 : 50 - w;
    return `<span class="meter" title="conviction ${v >= 0 ? "+" : ""}${v.toFixed(2)}"><span class="mid"></span><span class="fill ${v >= 0 ? "pos" : "neg"}" style="left:${left}%;width:${w}%"></span></span>`;
  }
  const actionPill = (a) => `<span class="pill ${ACTION_CLS[a] || "listed"}">${esc(a)}</span>`;
  function chips(votes) {
    return `<div class="chips">${votes.map((v) => {
      const a = AG[v.agent] || {};
      return `<span class="chip ${tone(v.stance)}" title="${esc(a.title || v.agent)}: ${esc(v.word)} (${v.stance >= 0 ? "+" : ""}${v.stance}) — ${esc(v.reason)}">${a.emoji || "•"} ${v.stance >= 0 ? "+" : ""}${v.stance.toFixed(2)}</span>`;
    }).join("")}</div>`;
  }

  // ---------------------------------------------------------------- chief summary
  function chief() {
    const s = D.summary, m = D.market, al = s.allocation;
    const vt = m.verdict === "RISK-ON" ? "up" : m.verdict === "RISK-OFF" ? "down" : "warn";
    $("#chief").innerHTML = `
      <div class="chief-head"><span class="big-emoji">👔</span><div>
        <div class="muted">Chief Advisor ka faisla · ${esc(D.today)}</div>
        <div class="verdict ${vt}">${esc(m.verdict)}</div><div><b>${esc(s.stance)}</b></div></div></div>
      <ul class="summary">${s.lines.map((l) => `<li>${esc(l)}</li>`).join("")}</ul>
      <div class="alloc" title="Capital allocation">
        <span style="width:${al.stocks_pct}%;background:var(--accent)"></span><span style="width:${al.ipo_pct}%;background:#8b5cf6"></span><span style="width:${al.cash_pct}%;background:var(--surface-2)"></span>
      </div>
      <div class="alloc-legend"><span><i style="background:var(--accent)"></i>Shares ${al.stocks_pct}%</span><span><i style="background:#8b5cf6"></i>IPO ${al.ipo_pct}%</span><span><i style="background:var(--surface-2);border:1px solid var(--border)"></i>Cash ${al.cash_pct}% (min ${al.cash_floor_pct}%)</span></div>
      <div class="stats mini">
        ${[["BUY", s.counts.buy, "up"], ["WATCH", s.counts.watch, ""], ["AVOID", s.counts.avoid, "down"], ["IPO apply", s.counts.ipo_apply, "up"], ["Agents", D.agents.length, ""], ["Messages", D.messages.length, ""]]
          .map(([l, v, c]) => `<div class="stat"><div class="label">${l}</div><div class="value ${c}">${v}</div></div>`).join("")}
      </div>`;
  }

  // ---------------------------------------------------------------- IPO cards
  function ipoCards() {
    const rows = D.decisions.filter((d) => d.kind === "ipo");
    $("#ipoCards").innerHTML = rows.map((d) => `
      <article class="card-call" data-target="${esc(d.target)}" tabindex="0">
        <div class="cc-head"><div><b>${esc(d.name)}</b>${d.type === "SME" ? '<span class="pill sme">SME</span>' : ""}<div class="muted small">${esc(d.status)} · score ${d.score}/100</div></div>${actionPill(d.action)}</div>
        <div class="cc-row">${meter(d.conviction)}<span class="muted small">confidence ${d.confidence}%</span></div>
        <div class="horizon">⏳ ${esc(d.horizon_text)}</div>
        ${d.exit_plan ? `<p class="small">${esc(d.exit_plan)}</p>` : ""}
        <div class="kv small">
          <div><div class="k">GMP</div><div class="v ${tone(d.gmp)}">₹${num(d.gmp)}</div></div>
          <div><div class="k">Est. gain</div><div class="v ${tone(d.est_gain_pct)}">${pct(d.est_gain_pct)}</div></div>
          <div><div class="k">1 lot</div><div class="v">₹${num(d.min_investment, 0)}</div></div>
          <div><div class="k">Profit/lot (est)</div><div class="v ${tone(d.est_profit_per_lot)}">₹${num(d.est_profit_per_lot, 0)}</div></div>
        </div>
        ${d.lots && d.action.startsWith("APPLY") ? `<p class="small">🎟️ ${esc(d.lots)}</p>` : ""}
        ${d.vetoed ? `<p class="small down">🛡️ ${esc(d.vetoed)}</p>` : ""}
        <div class="pc small">${d.pros.length ? `<div><b class="up">+</b> ${esc(d.pros[0])}</div>` : ""}${d.cons.length ? `<div><b class="down">−</b> ${esc(d.cons[0])}</div>` : ""}</div>
        ${chips(d.votes)}
        <div class="muted small">📅 close ${esc(d.dates.close || "—")} · allotment ${esc(d.dates.allotment || "—")} · listing ${esc(d.dates.listing || "—")}</div>
        <button class="btn small" type="button">💬 Bahas dekho</button>
      </article>`).join("") || '<p class="muted">Koi active IPO nahi.</p>';
  }

  // ---------------------------------------------------------------- stock table
  function stockTable() {
    const rows = D.decisions.filter((d) => d.kind === "stock");
    $("#stockTable").innerHTML = `<thead><tr><th>Stock</th><th>Call</th><th>Kitne time</th><th class="num">Entry</th><th class="num">Stop</th><th class="num">Target</th><th class="num">R:R</th><th class="num">Odds</th><th>Conviction</th><th>Agents</th></tr></thead><tbody>` +
      rows.map((d) => {
        const p = d.plan && ["BUY", "WATCH"].includes(d.action) ? d.plan : null;
        return `<tr data-target="${esc(d.target)}" tabindex="0"><td><b>${esc(d.target)}</b><div class="meta muted">${d.price ? "₹" + num(d.price) : ""}</div></td>
          <td>${actionPill(d.action)}${d.vetoed ? `<div class="meta down" title="${esc(d.vetoed)}">🛡️ veto</div>` : ""}</td>
          <td>${esc(d.horizon_text)}</td>
          <td class="num">${p ? num(p.entry) : "—"}</td><td class="num down">${p ? num(p.stop) : "—"}</td><td class="num up">${p ? num(p.target) : "—"}</td>
          <td class="num">${p ? p.rr : "—"}</td><td class="num">${p ? Math.round(p.p_target * 100) + "%" : "—"}</td>
          <td>${meter(d.conviction)}</td><td>${chips(d.votes.slice(0, 6))}</td></tr>`;
      }).join("") + "</tbody>";
  }

  // ---------------------------------------------------------------- network graph
  function graph() {
    const names = D.agents.map((a) => a.name);
    const W = 620, H = 560, cx = W / 2, cy = H / 2 + 6, R = 225;
    const pos = {};
    const ring = names.filter((n) => n !== "chief");
    ring.forEach((n, i) => {
      const t = -Math.PI / 2 + (i / ring.length) * Math.PI * 2;
      pos[n] = [cx + R * Math.cos(t), cy + R * Math.sin(t)];
    });
    pos.chief = [cx, cy];
    const maxMsg = Math.max(1, ...D.relations.map((e) => e.messages || 0));
    let svg = `<svg viewBox="0 0 ${W} ${H}" class="agent-graph" role="img" aria-label="Agent network"><defs>${Object.entries(REL_COLOR).map(([k, c]) =>
      `<marker id="ar-${k}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="${c}"/></marker>`).join("")}</defs>`;
    D.relations.forEach((e, i) => {
      if (hiddenRel.has(e.type)) return;
      const [x1, y1] = pos[e.from], [x2, y2] = pos[e.to];
      const dx = x2 - x1, dy = y2 - y1, L = Math.hypot(dx, dy) || 1, r0 = 24;
      const ax = x1 + (dx / L) * r0, ay = y1 + (dy / L) * r0, bx = x2 - (dx / L) * r0, by = y2 - (dy / L) * r0;
      const on = e.from === selected || e.to === selected;
      const w = e.type === "peer" ? 0.6 : 1.1 + 2.4 * ((e.messages || 0) / maxMsg);
      svg += `<line x1="${ax}" y1="${ay}" x2="${bx}" y2="${by}" stroke="${REL_COLOR[e.type]}" stroke-width="${on ? w + 1 : w}" opacity="${on ? 0.95 : selected ? 0.18 : 0.55}" ${e.type !== "peer" ? `marker-end="url(#ar-${e.type})"` : ""}><title>${esc(e.from)} → ${esc(e.to)} · ${esc(e.type)}: ${esc(e.note)} · ${e.messages || 0} messages</title></line>`;
    });
    names.forEach((n) => {
      const a = AG[n], [x, y] = pos[n], on = n === selected;
      const lx = x + (x < cx - 5 ? -1 : x > cx + 5 ? 1 : 0) * 0, ly = y + (y < cy ? -30 : 38);
      svg += `<g class="node${on ? " on" : ""}" data-agent="${esc(n)}" tabindex="0"><circle cx="${x}" cy="${y}" r="${n === "chief" ? 30 : 22}" fill="var(--surface)" stroke="${on ? "var(--accent)" : "var(--border)"}" stroke-width="${on ? 3 : 1.5}"/>` +
        `<text x="${x}" y="${y + 7}" text-anchor="middle" font-size="${n === "chief" ? 26 : 20}">${esc(a.emoji)}</text>` +
        `<text x="${lx}" y="${n === "chief" ? y + 48 : ly}" text-anchor="middle" font-size="11.5" font-weight="600" fill="var(--text)">${esc(a.title)}</text></g>`;
    });
    svg += "</svg>";
    $("#graph").innerHTML = svg;
    $("#graph").querySelectorAll(".node").forEach((g) => {
      const pick = () => { selected = g.dataset.agent; graph(); agentPanel(); };
      g.addEventListener("click", pick);
      g.addEventListener("keydown", (ev) => { if (ev.key === "Enter") pick(); });
    });
  }

  function relFilters() {
    const counts = {};
    D.relations.forEach((e) => (counts[e.type] = (counts[e.type] || 0) + 1));
    $("#relFilters").innerHTML = Object.keys(REL_COLOR).filter((k) => counts[k]).map((k) =>
      `<label class="rel" title="${esc(D.relation_types[k])}"><input type="checkbox" data-rel="${k}" ${hiddenRel.has(k) ? "" : "checked"}/><i style="background:${REL_COLOR[k]}"></i>${k} (${counts[k]})</label>`).join("");
    $("#relFilters").addEventListener("change", (e) => {
      const k = e.target.dataset.rel;
      if (!k) return;
      e.target.checked ? hiddenRel.delete(k) : hiddenRel.add(k);
      graph();
    });
  }

  function agentPanel() {
    const a = AG[selected];
    const rels = D.relations.filter((e) => (e.from === selected || e.to === selected) && e.type !== "peer");
    const peers = D.relations.filter((e) => (e.from === selected || e.to === selected)).length;
    const msgs = D.messages.filter((m) => m.sender === selected).slice(0, 8);
    $("#agentPanel").innerHTML = `
      <h2>${a.emoji} ${esc(a.title)} <span class="muted">(${esc(a.name)})</span></h2>
      <p>${esc(a.role)}</p>
      <div class="kv small">
        <div><div class="k">Vote weight</div><div class="v">${a.weight}</div></div>
        <div><div class="k">Trust (learned)</div><div class="v">×${a.trust}</div></div>
        <div><div class="k">Sent / received</div><div class="v">${a.sent} / ${a.received}</div></div>
        <div><div class="k">Connections</div><div class="v">${peers} (${rels.length} typed)</div></div>
      </div>
      <div class="small"><b>Inputs:</b> ${a.inputs.map(esc).join(", ") || "—"}</div>
      <h3>Rishte (relations)</h3>
      <ul class="rels small">${rels.map((e) => {
        const other = e.from === selected ? e.to : e.from, dir = e.from === selected ? "→" : "←";
        return `<li><i style="background:${REL_COLOR[e.type]}"></i><b>${esc(e.type)}</b> ${dir} ${AG[other].emoji} ${esc(AG[other].title)} <span class="muted">— ${esc(e.note)} · ${e.messages} msgs</span></li>`;
      }).join("") || '<li class="muted">Sirf peer links</li>'}</ul>
      <h3>Findings</h3>
      <ul class="small">${a.findings.map((f) => `<li>${esc(f)}</li>`).join("") || '<li class="muted">—</li>'}</ul>
      <h3>Isne kya kaha</h3>
      <ul class="small">${msgs.map((m) => `<li><span class="pill listed">R${m.round} ${esc(m.kind)}</span> ${m.target ? `<b>${esc(name(m.target))}</b>: ` : ""}${esc(m.text)}</li>`).join("")}</ul>`;
  }

  // ---------------------------------------------------------------- log + debate
  const name = (t) => (D.decisions.find((d) => d.target === t) || {}).name || t;

  function msgRow(m) {
    const s = AG[m.sender] || {}, to = m.to === "*" ? "📣 sab" : `${(AG[m.to] || {}).emoji || ""} ${(AG[m.to] || {}).title || m.to}`;
    return `<li class="msg k-${esc(m.kind)}"><span class="pill listed">R${m.round}</span> <b>${s.emoji || ""} ${esc(s.title || m.sender)}</b> <span class="muted">→ ${esc(to)}</span>
      <span class="pill kind">${esc(m.kind)}</span>${m.target ? ` <span class="muted">[${esc(name(m.target))}]</span>` : ""}<div>${esc(m.text)}</div></li>`;
  }

  function logFilters() {
    const opt = (v, l) => `<option value="${esc(v)}">${esc(l)}</option>`;
    $("#fAgent").innerHTML = opt("", "Sab agents") + D.agents.map((a) => opt(a.name, `${a.emoji} ${a.title}`)).join("");
    $("#fTarget").innerHTML = opt("", "Sab targets") + D.decisions.map((d) => opt(d.target, d.name)).join("");
    $("#fKind").innerHTML = opt("", "Sab types") + [...new Set(D.messages.map((m) => m.kind))].map((k) => opt(k, k)).join("");
    ["#fAgent", "#fTarget", "#fKind"].forEach((s) => $(s).addEventListener("change", log));
  }

  function log() {
    const a = $("#fAgent").value, t = $("#fTarget").value, k = $("#fKind").value;
    const rows = D.messages.filter((m) => (!a || m.sender === a || m.to === a) && (!t || m.target === t) && (!k || m.kind === k));
    $("#log").innerHTML = rows.slice(0, 250).map(msgRow).join("") + (rows.length > 250 ? `<li class="muted">… ${rows.length - 250} aur</li>` : "");
  }

  function debate(target) {
    const d = D.decisions.find((x) => x.target === target);
    if (!d) return;
    const ms = D.messages.filter((m) => m.target === target);
    $("#debateBody").innerHTML = `<h2>${esc(d.name)} ${actionPill(d.action)}</h2>
      <p>${meter(d.conviction)} conviction <b>${d.conviction >= 0 ? "+" : ""}${d.conviction.toFixed(2)}</b> · agreement ${Math.round(d.agreement * 100)}% · ⏳ ${esc(d.horizon_text)}</p>
      ${d.exit_plan ? `<p>${esc(d.exit_plan)}</p>` : ""}
      ${d.vetoed ? `<p class="down">🛡️ Risk veto: ${esc(d.vetoed)}</p>` : ""}
      ${d.notes && d.notes.length ? `<p class="muted small">${d.notes.map(esc).join(" · ")}</p>` : ""}
      <h3>Votes</h3>
      <table class="ipo-table small"><thead><tr><th>Agent</th><th class="num">Stance</th><th class="num">Weight</th><th>Horizon</th><th>Kyun</th></tr></thead><tbody>
      ${d.votes.map((v) => `<tr><td>${(AG[v.agent] || {}).emoji || ""} ${esc((AG[v.agent] || {}).title || v.agent)}</td><td class="num ${tone(v.stance)}">${v.stance >= 0 ? "+" : ""}${v.stance.toFixed(2)}</td><td class="num">${v.weight}</td><td>${esc(v.horizon || "—")}</td><td class="wrap">${esc(v.reason)}</td></tr>`).join("")}
      </tbody></table>
      <h3>Bahas (round by round)</h3><ol class="log">${ms.map(msgRow).join("")}</ol>`;
    $("#debate").showModal();
  }

  function reviews() {
    const s = D.summary;
    $("#reviews").innerHTML = s.reviews.length ? `<ul class="rels small">${s.reviews.map((r) => `<li><b>${esc(r.date)}</b> · ${esc(r.target)} — ${esc(r.what)}</li>`).join("")}</ul>` : '<p class="muted">—</p>';
    $("#alerts").innerHTML = s.alerts.length ? s.alerts.map((a) => `<code class="cmd">${esc(a)}</code>`).join("") : '<p class="muted">—</p>';
    const sc = D.scorecard;
    $("#scorecard").innerHTML = sc && Object.keys(sc.agents || {}).length
      ? `<table class="ipo-table small"><thead><tr><th>Agent</th><th class="num">Hit rate</th><th class="num">Calls</th><th class="num">Trust</th></tr></thead><tbody>${Object.entries(sc.agents).sort((a, b) => b[1].hit_rate - a[1].hit_rate)
          .map(([n, v]) => `<tr><td>${(AG[n] || {}).emoji || ""} ${esc((AG[n] || {}).title || n)}</td><td class="num">${v.hit_rate}%</td><td class="num">${v.samples}</td><td class="num">×${v.trust}</td></tr>`).join("")}</tbody></table>`
      : '<p class="muted">Abhi data nahi. Live data pe roz <code>agents run</code> chalne ke ~1–2 hafte baad har agent ki hit-rate yahan dikhegi, aur jo agent zyada sahi hoga uska vote weight apne aap badhega.</p>';
  }

  function bind() {
    document.addEventListener("click", (e) => {
      const el = e.target.closest("[data-target]");
      if (el && !e.target.closest("dialog")) debate(el.dataset.target);
    });
    document.addEventListener("keydown", (e) => {
      const el = e.target.closest && e.target.closest("[data-target]");
      if (el && e.key === "Enter") debate(el.dataset.target);
    });
  }

  async function init() {
    try {
      const r = await fetch("data/agents.json", { cache: "no-store" });
      if (!r.ok) throw new Error(r.status);
      D = await r.json();
    } catch (e) {
      $("#chief").innerHTML = '<p class="muted">agents.json nahi mila — <code>python -m tradebrain agents publish</code> chalayein.</p>';
      return;
    }
    D.agents.forEach((a) => (AG[a.name] = a));
    $("#demoBanner").hidden = !(D.demo || D.ipo_demo);
    $("#generated").textContent = "Generated: " + D.generatedAt;
    chief(); ipoCards(); stockTable(); relFilters(); graph(); agentPanel(); logFilters(); log(); reviews(); bind();
  }
  init();
})();
