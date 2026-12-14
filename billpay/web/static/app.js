"use strict";
/* BillPay review UI. Vanilla JS, no external requests (strict CSP). */

const STATES = ["ACTIVE", "LAPSED", "NOT_DUE", "INSUFFICIENT_DATA", "IMMATURE"];
const STATE_COLOR = {
  ACTIVE: "var(--series-1)", LAPSED: "var(--series-2)", NOT_DUE: "var(--series-3)",
  INSUFFICIENT_DATA: "var(--series-4)", IMMATURE: "var(--series-5)",
};
const INTERVIEWS = {
  "CMP-10749": "E01", "CMP-10041": "E02", "CMP-10659": "E03", "CMP-10888": "E04",
  "CMP-10076": "E05", "CMP-10088": "E06", "CMP-10048": "E07", "CMP-10818": "E08",
  "CMP-10062": "E09", "CMP-10392": "E10", "CMP-10701": "E11", "CMP-10019": "E12",
};

let DS = "default";
const cache = {};
const $ = (s, el = document) => el.querySelector(s);
const esc = (v) => String(v == null ? "" : v).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const fmtInt = (n) => (n == null || n === "" ? "–" : Number(n).toLocaleString("en-US", { maximumFractionDigits: 0 }));
const fmtMXN = (n) => (n == null || n === "" ? "–" : "MXN " + Number(n).toLocaleString("en-US", { maximumFractionDigits: 0 }));
const fmtPct = (n, d = 0) => (n == null || n === "" ? "–" : (Number(n) * 100).toFixed(d) + "%");

async function api(path) {
  const key = DS + path;
  if (cache[key]) return cache[key];
  const sep = path.includes("?") ? "&" : "?";
  const res = await fetch(path + (DS === "default" ? "" : sep + "ds=" + DS));
  const body = await res.json().catch(() => ({ error: "bad response" }));
  if (!res.ok) throw new Error(body.error || res.statusText);
  cache[key] = body;
  return body;
}

function notice(msg, isError) {
  const el = $("#notice");
  if (!msg) { el.hidden = true; return; }
  el.hidden = false;
  el.className = "notice" + (isError ? " error" : "");
  el.textContent = msg;
}

/* Swatches are SVG with fill/stroke attributes: the CSP forbids inline style attributes. */
const svgDot = (c) => `<svg class="sw" width="10" height="10" aria-hidden="true"><circle cx="5" cy="5" r="4.5" fill="${c}"></circle></svg>`;
const svgBox = (c) => `<svg class="sw" width="12" height="12" aria-hidden="true"><rect width="12" height="12" rx="3" fill="${c}"></rect></svg>`;
const svgLine = (c, dash) => `<svg class="sw" width="16" height="8" aria-hidden="true"><line x1="1" y1="4" x2="15" y2="4" stroke="${c}" stroke-width="2.5" stroke-linecap="round" ${dash ? 'stroke-dasharray="4 3"' : ""}></line></svg>`;

/* ---------- tooltip ---------- */
const tip = $("#tooltip");
function showTip(evt, html) {
  tip.innerHTML = html; tip.hidden = false;
  const x = Math.min(evt.clientX + 14, window.innerWidth - tip.offsetWidth - 8);
  const y = Math.min(evt.clientY + 14, window.innerHeight - tip.offsetHeight - 8);
  tip.style.left = x + "px"; tip.style.top = y + "px";
}
function hideTip() { tip.hidden = true; }

/* ---------- generic renderers ---------- */
function table(rows, cols, opts = {}) {
  if (!rows || !rows.length) return '<p class="muted">Nothing to show.</p>';
  cols = cols || Object.keys(rows[0]).filter((k) => typeof rows[0][k] !== "object" || rows[0][k] === null);
  const head = cols.map((c) => `<th class="${opts.num && opts.num.includes(c) ? "num" : ""}">${esc(c)}</th>`).join("");
  const body = rows.map((r, i) => {
    const tds = cols.map((c) => {
      const v = opts.format && opts.format[c] ? opts.format[c](r[c], r) : esc(r[c]);
      return `<td class="${opts.num && opts.num.includes(c) ? "num" : ""}">${v}</td>`;
    }).join("");
    return `<tr data-i="${i}" class="${opts.rowClass || ""}">${tds}</tr>`;
  }).join("");
  return `<table><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table>`;
}
function kv(obj) {
  return '<div class="kv">' + Object.entries(obj).filter(([, v]) => typeof v !== "object" || v === null)
    .map(([k, v]) => `<div><span>${esc(k)}</span><span>${esc(v)}</span></div>`).join("") + "</div>";
}
function stateCell(s) {
  return `<span class="state">${svgDot(STATE_COLOR[s] || "var(--text-secondary)")}${esc(s)}</span>`;
}

/* ---------- overview ---------- */
async function renderOverview() {
  const s = await api("/api/summary");
  const n = s.companies;
  const st = s.states;
  const mature = n - (st.IMMATURE || 0);
  const tiles = [
    ["Companies", fmtInt(n), "activated Jan 2025 – Jun 2026"],
    ["Mature (activated before 8 Jan 2026)", fmtInt(mature), ""],
    ["ACTIVE", fmtInt(st.ACTIVE), fmtPct(st.ACTIVE / mature) + " of mature"],
    ["LAPSED (real loss)", fmtInt(st.LAPSED), fmtPct(st.LAPSED / mature) + " of mature"],
    ["NOT_DUE + INSUFFICIENT_DATA", fmtInt((st.NOT_DUE || 0) + (st.INSUFFICIENT_DATA || 0)), "not losses: nothing due, or Clara blind"],
  ];
  $("#tiles").innerHTML = tiles.map(([l, v, sub]) => `<div class="tile"><div class="label">${esc(l)}</div><div class="value">${v}</div><div class="sub">${esc(sub)}</div></div>`).join("");
  stateBar(st, n);
  if (s.warnings && s.warnings.length) notice("Data warnings: " + s.warnings.join(" · "));
  api("/api/retention").then(renderCurve).catch((e) => { $("#curve").innerHTML = `<p class="muted">${esc(e.message)}</p>`; });
  api("/api/findings").then(renderFindings).catch((e) => { $("#findings").innerHTML = `<p class="muted">${esc(e.message)}</p>`; });
}

function stateBar(st, n) {
  const W = 1000, H = 34;
  let x = 0, segs = "";
  STATES.forEach((s) => {
    const v = st[s] || 0; if (!v) return;
    const w = (v / n) * W;
    segs += `<rect x="${x + 1}" y="0" width="${Math.max(w - 2, 1)}" height="${H}" rx="4" fill="${STATE_COLOR[s]}" data-s="${s}" data-v="${v}"></rect>`;
    x += w;
  });
  const legend = STATES.map((s) => `<span>${svgBox(STATE_COLOR[s])}${s} ${fmtInt(st[s] || 0)} (${fmtPct((st[s] || 0) / n)})</span>`).join("");
  $("#state-bar").innerHTML = `<svg viewBox="0 0 ${W} ${H}" width="100%" height="${H}" preserveAspectRatio="none" role="img" aria-label="Companies by retention state">${segs}</svg><div class="legend">${legend}</div>`;
  $("#state-bar svg").addEventListener("mousemove", (e) => {
    const r = e.target.closest("rect"); if (!r) return hideTip();
    showTip(e, `<strong>${r.dataset.s}</strong><br>${fmtInt(r.dataset.v)} companies · ${fmtPct(r.dataset.v / n, 1)}`);
  });
  $("#state-bar svg").addEventListener("mouseleave", hideTip);
}

/* Line chart: series = [{name, color, dash, points:[[x,y],...]}], y in percent. */
function lineChart(el, series, opts) {
  const W = 900, H = 320, m = { l: 44, r: 120, t: 12, b: 34 };
  const xs = series.flatMap((s) => s.points.map((p) => p[0]));
  const x0 = Math.min(...xs), x1 = Math.max(...xs);
  const y0 = opts.yMin != null ? opts.yMin : 0, y1 = 100;
  const X = (v) => m.l + ((v - x0) / Math.max(1, x1 - x0)) * (W - m.l - m.r);
  const Y = (v) => m.t + (1 - (v - y0) / (y1 - y0)) * (H - m.t - m.b);
  let g = "";
  for (let v = y0; v <= y1; v += 20) g += `<g class="grid"><line x1="${m.l}" x2="${W - m.r}" y1="${Y(v)}" y2="${Y(v)}"></line></g><text x="${m.l - 8}" y="${Y(v) + 4}" text-anchor="end">${v}%</text>`;
  for (let v = x0; v <= x1; v++) if ((v - x0) % (opts.xStep || 1) === 0) g += `<text x="${X(v)}" y="${H - m.b + 18}" text-anchor="middle">${v}</text>`;
  g += `<text x="${(m.l + W - m.r) / 2}" y="${H - 2}" text-anchor="middle">${esc(opts.xLabel || "")}</text>`;
  const labels = [];
  series.forEach((s) => {
    const d = s.points.map((p, i) => `${i ? "L" : "M"}${X(p[0]).toFixed(1)},${Y(p[1]).toFixed(1)}`).join("");
    g += `<path d="${d}" fill="none" stroke="${s.color}" stroke-width="2" ${s.dash ? 'stroke-dasharray="5 4"' : ""} stroke-linejoin="round" stroke-linecap="round"></path>`;
    const last = s.points[s.points.length - 1];
    if (last) labels.push({ y: Y(last[1]), x: X(last[0]), s });
  });
  labels.sort((a, b) => a.y - b.y);
  for (let i = 1; i < labels.length; i++) if (labels[i].y - labels[i - 1].y < 14) labels[i].y = labels[i - 1].y + 14;
  labels.forEach((l) => { g += `<text x="${l.x + 8}" y="${l.y + 4}" class="end-label">${esc(l.s.label || l.s.name)}</text>`; });
  g += `<line id="xhair" y1="${m.t}" y2="${H - m.b}" stroke="var(--text-secondary)" stroke-width="1" visibility="hidden"></line>`;
  g += `<rect x="${m.l}" y="${m.t}" width="${W - m.l - m.r}" height="${H - m.t - m.b}" fill="transparent" id="hit"></rect>`;
  el.innerHTML = `<svg viewBox="0 0 ${W} ${H}" width="100%" role="img" aria-label="${esc(opts.label || "chart")}">${g}</svg>` +
    `<div class="legend">${series.map((s) => `<span>${svgLine(s.color, s.dash)}${esc(s.name)}</span>`).join("")}</div>`;
  const svg = el.querySelector("svg"), hair = el.querySelector("#xhair");
  el.querySelector("#hit").addEventListener("mousemove", (e) => {
    const pt = svg.createSVGPoint(); pt.x = e.clientX; pt.y = e.clientY;
    const loc = pt.matrixTransform(svg.getScreenCTM().inverse());
    const xv = Math.round(x0 + ((loc.x - m.l) / (W - m.l - m.r)) * (x1 - x0));
    hair.setAttribute("x1", X(xv)); hair.setAttribute("x2", X(xv)); hair.setAttribute("visibility", "visible");
    const rows = series.map((s) => { const p = s.points.find((q) => q[0] === xv); return p ? `<div>${svgLine(s.color, s.dash)} ${esc(s.name)}: <strong>${p[1].toFixed(1)}%</strong></div>` : ""; }).join("");
    showTip(e, `<strong>${esc(opts.xLabel || "x")} ${xv}</strong>${rows}`);
  });
  el.querySelector("#hit").addEventListener("mouseleave", () => { hair.setAttribute("visibility", "hidden"); hideTip(); });
}

function renderCurve(data) {
  // Expected: {note, series: [{name, kind, points:[[period, pct]]}]} or {dashboard:{cohort:{period:pct}}, corrected:{...}}
  const palette = ["var(--series-1)", "var(--series-2)", "var(--series-3)", "var(--series-4)"];
  let series = [];
  if (Array.isArray(data.series)) {
    const short = (s) => (s.kind === "dashboard" ? "Dashboard" : /offer cohorts/i.test(s.name) ? "FIN0_120 offer" : /<= ?2/.test(s.name) ? "No offer, small" : />= ?3/.test(s.name) ? "No offer, mid" : s.name.slice(0, 18));
    series = data.series.map((s, i) => ({ name: s.name, label: short(s), color: palette[i % 4], dash: s.kind === "dashboard", points: s.points }));
  }
  $("#curve-note").textContent = data.note || "";
  if (!series.length) { $("#curve").innerHTML = "<pre class='story'>" + esc(JSON.stringify(data, null, 1).slice(0, 2000)) + "</pre>"; return; }
  lineChart($("#curve"), series, { xLabel: "30-day period since activation", label: "Retention curves", yMin: 0 });
}

function renderFindings(list) {
  $("#findings").innerHTML = (list || []).map((f) =>
    `<div class="finding"><span class="num">${esc(f.number)}</span><strong>${esc(f.title)}</strong><div class="muted">${esc(f.detail)}</div></div>`).join("");
}

/* ---------- review ---------- */
let REVIEW = [];
async function renderReview() {
  REVIEW = await api("/api/review");
  const sel = $("#f-state");
  if (sel.options.length === 1) STATES.forEach((s) => sel.add(new Option(s, s)));
  drawReview();
}
function drawReview() {
  const q = $("#f-search").value.trim().toUpperCase();
  const s = $("#f-state").value, o = $("#f-offer").value;
  const rows = REVIEW.filter((r) => (!q || r.company_id.includes(q)) && (!s || r.retention_state === s) &&
    (!o || (o === "-" ? !r.offer_code : r.offer_code === o)));
  $("#review-count").textContent = `${rows.length} of ${REVIEW.length} companies. Click a row to see its story.`;
  const shown = rows.slice(0, 500);
  $("#review-table").innerHTML = table(shown,
    ["company_id", "retention_state", "billpay_share_3m", "not_auto_matched_share_3m", "contribution_3m_mxn", "acquisition_channel", "offer_code", "employee_band", "finance_team_size", "erp_type"],
    { num: ["billpay_share_3m", "not_auto_matched_share_3m", "contribution_3m_mxn", "finance_team_size"], rowClass: "clickable", format: { retention_state: stateCell } }).replace(/^<table>|<\/table>$/g, "");
  $("#review-table").onclick = (e) => { const tr = e.target.closest("tr[data-i]"); if (tr) openCompany(shown[+tr.dataset.i].company_id); };
}

/* ---------- company ---------- */
function openCompany(cid) {
  selectTab("company");
  $("#company-id").value = cid;
  renderCompany(cid);
}
async function renderCompany(cid) {
  const out = $("#company-out");
  out.innerHTML = '<p class="muted">Loading…</p>';
  try {
    const d = await api("/api/company/" + encodeURIComponent(cid));
    if (d.known === false) { out.innerHTML = `<div class="notice error">${esc(d.message)}</div>`; return; }
    const r = d.review || {};
    let html = `<div class="card"><h2>${esc(cid)} ${INTERVIEWS[cid] ? `<span class="badge">interview ${INTERVIEWS[cid]}</span>` : ""} ${stateCell(r.retention_state)}</h2>`;
    html += `<h3>What happened</h3><ul class="reasons">${(d.story || []).map((x) => `<li>${esc(x)}</li>`).join("")}</ul>`;
    html += `<h3>Why this state (rules of Annex 1)</h3><ul class="reasons">${(r.reasons || []).map((x) => `<li>${esc(x)}</li>`).join("")}</ul>`;
    html += `<h3>Five columns</h3>` + kv({ retention_state: r.retention_state, billpay_share_3m: r.billpay_share_3m, not_auto_matched_share_3m: r.not_auto_matched_share_3m, contribution_3m_mxn: r.contribution_3m_mxn });
    html += "<h3>Profile</h3>" + kv(d.profile || {}) + "</div>";
    const mix = (o) => (o && typeof o === "object" ? Object.entries(o).map(([k, v]) => `${k} ${v}`).join(" · ") : esc(o));
    const months = (d.months || []).map((m) => ({ ...m, origin_mix: mix(m.origin_mix), provider_mix: mix(m.provider_mix), due_paid_pct: mix(m.due_paid_pct) }));
    const mcols = ["month", "settled", "rejected", "settled_mxn", "origin_mix", "provider_mix", "credit_funded_pct", "not_auto_matched_pct", "obligations_due", "due_paid_pct", "contribution_mxn", "support_contacts", "matching_minutes"];
    html += `<div class="card"><h2>Month by month</h2><p class="muted">due_paid_pct: share of the amount due that month paid through BillPay, outside, unknown, or still open.</p><div class="table-wrap">${table(months, mcols, {
      num: ["settled", "rejected", "settled_mxn", "credit_funded_pct", "not_auto_matched_pct", "obligations_due", "contribution_mxn", "support_contacts", "matching_minutes"],
      format: { settled_mxn: (v) => fmtInt(v), contribution_mxn: (v) => fmtInt(v), origin_mix: (v) => v, provider_mix: (v) => v, due_paid_pct: (v) => v } })}</div></div>`;
    if (d.coverage && d.coverage.length) html += `<div class="card"><h2>Data coverage</h2>${table(d.coverage)}</div>`;
    html += `<div class="card" id="sugg"><h2>Suggested links</h2><p class="muted">Loading…</p></div>`;
    out.innerHTML = html;
    renderSuggestions(cid);
  } catch (e) {
    out.innerHTML = `<div class="notice error">${esc(e.message)}</div>`;
  }
}
async function renderSuggestions(cid) {
  const el = $("#sugg");
  try {
    const d = await api("/api/suggestions/" + encodeURIComponent(cid));
    const rows = (d.payments || []).filter((p) => p.link_status !== "LINKED_AUTO").map((p) => {
      const top = (p.suggestions || [])[0] || {};
      return { payment_id: p.payment_id, created_at: p.created_at, amount: p.amount, origin: p.origin, provider: p.provider,
        link_status: p.link_status, current_link: p.current_link || "", suggested: top.obligation_ids || "—",
        kind: top.kind || "", confidence: top.confidence || "NONE", reason: top.reason || "no candidate", agrees: top.agrees_with_current_link || "" };
    }).sort((a, b) => (a.link_status === "UNLINKED" ? 0 : 1) - (b.link_status === "UNLINKED" ? 0 : 1) || (a.created_at < b.created_at ? 1 : -1));
    const s = d.summary || {};
    if (!rows.length) { el.innerHTML = "<h2>Suggested links</h2><p class='muted'>Every settled payment of this company was linked automatically.</p>"; return; }
    const cols = ["payment_id", "created_at", "amount", "origin", "provider", "link_status", "current_link", "suggested", "kind", "confidence", "reason"];
    el.innerHTML = `<h2>Suggested links: payments not linked automatically</h2>
      <p class="muted">${fmtInt(s.unlinked_payments)} still unlinked (${fmtInt(s.unlinked_with_high)} with a HIGH match) · ${fmtInt(s.linked_manually)} were linked by hand · about ${fmtInt(s.est_minutes_saved_if_accepted)} minutes saved if accepted (${esc(d.minutes_per_link)} min per manual link). For payments already linked by hand, the suggestion is shown next to what the customer chose. A person decides; nothing is linked automatically.</p>
      <div class="filters"><button class="btn small" id="sugg-export">Export decisions (CSV)</button></div>
      <div class="table-wrap">${table(rows, cols.concat(["decision"]), {
        num: ["amount"],
        format: { amount: (v) => fmtInt(v), confidence: (v) => `<span class="badge ${esc(v)}">${esc(v)}</span>`,
          suggested: (v, r) => esc(v) + (r.agrees === "Y" ? ' <span class="badge HIGH">= customer</span>' : r.agrees === "N" ? ' <span class="badge LOW">differs</span>' : ""),
          decision: (v, r) => (r.link_status === "UNLINKED" && r.suggested !== "—" ? `<span class="row-actions"><button class="btn small" data-a="ok">Accept</button><button class="btn small ghost" data-a="no">Reject</button></span>` : "") },
      })}</div>`;
    const decisions = {};
    el.querySelector("tbody").onclick = (e) => {
      const b = e.target.closest("button[data-a]"); if (!b) return;
      const tr = b.closest("tr"); const i = +tr.dataset.i;
      decisions[i] = b.dataset.a === "ok" ? "ACCEPTED" : "REJECTED";
      tr.className = decisions[i] === "ACCEPTED" ? "accepted" : "rejected";
    };
    $("#sugg-export").onclick = () => {
      const lines = [cols.concat(["decision"]).join(",")].concat(rows.map((r, i) =>
        cols.map((c) => csvCell(r[c])).concat([decisions[i] || (r.link_status === "UNLINKED" ? "PENDING" : "")]).join(",")));
      download(`${cid}_link_decisions.csv`, lines.join("\n"));
    };
  } catch (e) { el.innerHTML = `<h2>Suggested links</h2><p class="muted">${esc(e.message)}</p>`; }
}
function csvCell(v) {
  let s = v == null ? "" : String(v);
  if (typeof v === "string" && /^[=+\-@\t\r]/.test(s)) s = "'" + s; // CSV injection guard (text only)
  return /[",\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s;
}
function download(name, text) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([text], { type: "text/csv" }));
  a.download = name; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}

/* ---------- at-risk ---------- */
async function renderAtRisk() {
  const rows = await api("/api/atrisk");
  const list = Array.isArray(rows) ? rows : rows.rows || [];
  const cols = ["company_id", "employee_band", "finance_team_size", "erp_type", "main_provider", "unlinked_q1", "unlinked_q2", "unlinked_count_q2", "est_minutes_month", "contribution_3m_mxn", "bulk_per_file_q1", "bulk_per_file_q2", "open_suggestions_high", "risk_flags", "suggested_action"];
  const pct = (v) => (v == null || v === "" ? "–" : (Number(v) <= 1 ? fmtPct(v) : Number(v).toFixed(0) + "%"));
  $("#atrisk-table").innerHTML = table(list, cols, { rowClass: "clickable",
    num: ["finance_team_size", "unlinked_q1", "unlinked_q2", "unlinked_count_q2", "est_minutes_month", "contribution_3m_mxn", "bulk_per_file_q1", "bulk_per_file_q2", "open_suggestions_high"],
    format: { unlinked_q1: pct, unlinked_q2: pct, contribution_3m_mxn: (v) => fmtInt(v), est_minutes_month: (v) => fmtInt(v), risk_flags: (v) => esc(Array.isArray(v) ? v.join(", ") : v) } }).replace(/^<table>|<\/table>$/g, "");
  $("#atrisk-table").onclick = (e) => { const tr = e.target.closest("tr[data-i]"); if (tr) openCompany(list[+tr.dataset.i].company_id); };
  $("#dl-atrisk").onclick = (e) => { e.preventDefault(); download("at_risk.csv", [cols.join(",")].concat(list.map((r) => cols.map((c) => csvCell(r[c])).join(","))).join("\n")); };
}

/* ---------- evals ---------- */
const nice = (k, v) => {
  if (typeof v !== "number") return v;
  if (/precision|recall|coverage|share|rate|contains/.test(k) && v <= 1) return fmtPct(v, 1);
  return Number.isInteger(v) ? fmtInt(v) : v.toLocaleString("en-US", { maximumFractionDigits: 1 });
};
async function renderEvals() {
  $("#evals").innerHTML = '<p class="muted">Running the backtest (first time takes a few seconds)…</p>';
  const r = await api("/api/evals");
  const scalars = {}; const tables = [];
  Object.entries(r).forEach(([k, v]) => { if (v && typeof v === "object") tables.push([k, v]); else scalars[k] = nice(k, v); });
  let html = `<div class="notice">Read with care: ${fmtInt(r.companies_with_repeated_amounts)} companies have two open invoices with the same amount, so every replayed payment had one candidate. The score shows the information to link these payments was always there; today's matcher misses them because it tries once, before Provider A's per-payment detail arrives. Real books with repeated amounts will score lower.</div>`;
  html += kv(scalars);
  tables.forEach(([k, v]) => {
    let rows = Array.isArray(v) ? v : Object.entries(v).map(([key, val]) => (val && typeof val === "object" ? { segment: key, ...val } : { key, value: val }));
    rows = rows.map((row) => Object.fromEntries(Object.entries(row).map(([c, x]) => [c, nice(c, x)])));
    html += `<h3>${esc(k)}</h3><div class="table-wrap">${table(rows)}</div>`;
  });
  $("#evals").innerHTML = html;
}

/* ---------- tabs, upload ---------- */
const RENDER = { overview: renderOverview, review: renderReview, company: () => {}, atrisk: renderAtRisk, evals: renderEvals };
function selectTab(name) {
  document.querySelectorAll(".tabs button").forEach((b) => b.setAttribute("aria-selected", b.dataset.tab === name));
  document.querySelectorAll(".tab").forEach((t) => { t.hidden = t.id !== "tab-" + name; });
}
document.querySelectorAll(".tabs button").forEach((b) => b.addEventListener("click", () => {
  selectTab(b.dataset.tab);
  Promise.resolve(RENDER[b.dataset.tab]()).catch((e) => notice(e.message, true));
}));
$("#f-search").addEventListener("input", drawReview);
$("#f-state").addEventListener("change", drawReview);
$("#f-offer").addEventListener("change", drawReview);
$("#company-form").addEventListener("submit", (e) => { e.preventDefault(); const v = $("#company-id").value.trim().toUpperCase(); if (v) renderCompany(v); });
$("#interviewed").innerHTML = Object.entries(INTERVIEWS).map(([c, e]) => `<a href="#" data-c="${c}">${e}</a>`).join(" · ");
$("#interviewed").onclick = (e) => { const a = e.target.closest("a[data-c]"); if (a) { e.preventDefault(); openCompany(a.dataset.c); } };

function setDataset(key, label) {
  DS = key;
  $("#ds-label").textContent = label;
  $("#ds-reset").hidden = key === "default";
  $("#dl-review").href = "/api/review.csv" + (key === "default" ? "" : "?ds=" + key);
  REVIEW = [];
  selectTab("overview");
  renderOverview().catch((e) => notice(e.message, true));
}
$("#zip").addEventListener("change", async (e) => {
  const f = e.target.files[0]; if (!f) return;
  notice("Uploading and reviewing " + f.name + "…");
  try {
    const res = await fetch("/api/upload", { method: "POST", headers: { "Content-Type": "application/zip" }, body: f });
    const body = await res.json();
    if (!res.ok) throw new Error(body.error || res.statusText);
    notice(`Reviewed ${f.name}: ${body.companies} companies. Every tab now shows this dataset; it lives in memory only.`);
    setDataset(body.ds, "upload: " + f.name);
  } catch (err) { notice("Upload rejected: " + err.message, true); }
  e.target.value = "";
});
$("#ds-reset").addEventListener("click", () => { notice(""); setDataset("default", "packet"); });

renderOverview().catch((e) => notice(e.message, true));
