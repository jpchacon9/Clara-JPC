"use strict";
/* BillPay review UI. Vanilla JS, no external requests (strict CSP). */

const STATES = ["ACTIVE", "LAPSED", "NOT_DUE", "INSUFFICIENT_DATA", "IMMATURE"];
const FIELD_LABELS = { state: "Estado", from: "Antes", to: "Después", why_after: "Por qué ahora", amount_mxn: "Monto · MXN", status: "Estatus", link: "Conciliación", rank: "#", probability: "Riesgo", stake_mxn_month: "En juego al mes (MXN)", why: "Por qué", action: "Acción",
  company_id: "ID compañía", retention_state: "Estado", billpay_share_3m: "Share BillPay 3m",
  not_auto_matched_share_3m: "Sin auto-match 3m", contribution_3m_mxn: "Contribución 3m · MXN",
  acquisition_channel: "Canal", offer_code: "Oferta", employee_band: "Tamaño", finance_team_size: "Equipo fin.",
  erp_type: "ERP", source: "Fuente", companies: "Compañías", complete: "Completa", partial: "Parcial",
  disconnected: "Desconectada", period_from: "Desde", period_to: "Hasta", name: "Archivo", rows: "Filas",
  arm: "Grupo", activated_at: "Alta", payments_first_30d: "Pagos · 30 días", single_share_first_30d: "Share pago individual",
  contact: "Contacto CS", adopted: "Adoptó UUID", outcome: "Retención 60d", updated_at: "Actualizado",
  payments: "Pagos", confidence: "Confianza", suggested: "Propuesta", decision: "Decisión",
  decision_reason: "Motivo de decisión", payment_id: "ID de pago", created_at: "Fecha", amount: "Monto",
  origin: "Origen", provider: "Proveedor", main_provider: "Proveedor principal", link_status: "Conciliación",
  current_link: "Liga actual", kind: "Tipo", reason: "Motivo", reviewed_by: "Revisó", reviewed_at: "Fecha de revisión",
  unlinked_q1: "Sin ligar · Q1", unlinked_q2: "Sin ligar · Q2", unlinked_count_q2: "Pagos sin ligar · Q2",
  est_minutes_month: "Minutos manuales / mes", bulk_per_file_q1: "Pagos / archivo · Q1", bulk_per_file_q2: "Pagos / archivo · Q2",
  open_suggestions_high: "Sugerencias alta confianza", risk_flags: "Señales de riesgo", suggested_action: "Siguiente acción",
  settled: "Liquidados", rejected: "Rechazados", settled_mxn: "Liquidado · MXN", origin_mix: "Origen de pagos",
  provider_mix: "Mezcla de proveedor", credit_funded_pct: "Financiado · %", not_auto_matched_pct: "Sin auto-match · %",
  obligations_due: "Obligaciones vencidas", due_paid_pct: "Pagado por vencimiento · %", contribution_mxn: "Contribución · MXN",
  support_contacts: "Contactos de soporte", matching_minutes: "Minutos de conciliación", month: "Mes",
};
const STATE_COLOR = {
  ACTIVE: "var(--series-1)", LAPSED: "var(--series-2)", NOT_DUE: "var(--series-3)",
  INSUFFICIENT_DATA: "var(--series-4)", IMMATURE: "var(--series-5)",
};
const INTERVIEWS = {
  "CMP-10749": "E01", "CMP-10041": "E02", "CMP-10659": "E03", "CMP-10888": "E04",
  "CMP-10076": "E05", "CMP-10088": "E06", "CMP-10048": "E07", "CMP-10818": "E08",
  "CMP-10062": "E09", "CMP-10392": "E10", "CMP-10701": "E11", "CMP-10019": "E12",
};
const STATE_NAMES = { ACTIVE: "Activa", LAPSED: "Perdida", NOT_DUE: "Sin vencimientos", INSUFFICIENT_DATA: "Cobertura insuficiente", IMMATURE: "Reciente" };

const PAGE_API = 4;   // must match API_VERSION in server.py
let DS = "default";
let LANG = document.documentElement.getAttribute("lang") === "en" ? "en" : "es";
let CURRENT_CID = null;
const cache = {};
const $ = (s, el = document) => el.querySelector(s);
const esc = (v) => String(v == null ? "" : v).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const fmtInt = (n) => (n == null || n === "" ? "–" : Number(n).toLocaleString("en-US", { maximumFractionDigits: 0 }));
const fmtMXN = (n) => (n == null || n === "" ? "–" : "MXN " + Number(n).toLocaleString("en-US", { maximumFractionDigits: 0 }));
const fmtSignedMXN = (n) => (n == null || n === "" ? "–" : (Number(n) < 0 ? "−" : "+") + fmtMXN(Math.abs(Number(n))));
const fmtPct = (n, d = 0) => (n == null || n === "" ? "–" : (Number(n) * 100).toFixed(d) + "%");

/* Thin progress bar under the header while any request is in flight. */
let INFLIGHT = 0, LOAD_T = null;
function loading(d) {
  INFLIGHT = Math.max(0, INFLIGHT + d);
  const bar = document.getElementById("loadbar");
  if (!bar) return;
  clearTimeout(LOAD_T);
  if (INFLIGHT > 0) { bar.classList.remove("done"); bar.classList.add("on"); }
  else { bar.classList.add("done"); LOAD_T = setTimeout(() => bar.classList.remove("on", "done"), 400); }
}

async function api(path) {
  const key = DS + "|" + LANG + "|" + path;
  if (cache[key]) return cache[key];
  const params = [];
  if (DS !== "default") params.push("ds=" + encodeURIComponent(DS));
  if (LANG === "en") params.push("lang=en");
  loading(1);
  let res, body;
  try {
    res = await fetch(path + (params.length ? (path.includes("?") ? "&" : "?") + params.join("&") : ""));
    body = await res.json().catch(() => ({ error: "bad response" }));
  } finally { loading(-1); }
  if (res.status === 401) { window.location.reload(); throw new Error("sesión expirada"); }   // back to the sign-in screen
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
  if (!rows || !rows.length) return '<p class="muted">Sin datos para mostrar.</p>';
  cols = cols || Object.keys(rows[0]).filter((k) => typeof rows[0][k] !== "object" || rows[0][k] === null);
  const head = cols.map((c) => `<th class="${opts.num && opts.num.includes(c) ? "num" : ""}">${esc(FIELD_LABELS[c] || c)}</th>`).join("");
  const body = rows.map((r, i) => {
    const tds = cols.map((c) => {
      const v = opts.format && opts.format[c] ? opts.format[c](r[c], r) : esc(r[c]);
      const cls = [opts.num && opts.num.includes(c) ? "num" : "", opts.cellClass && opts.cellClass[c] ? opts.cellClass[c] : ""].join(" ").trim();
      return `<td class="${cls}">${v}</td>`;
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
  const stateName = STATE_NAMES[s] || s;
  return `<span class="state">${svgDot(STATE_COLOR[s] || "var(--text-secondary)")}${esc(stateName)}</span>`;
}

/* ---------- overview ---------- */
async function renderOverview() {
  const hl = renderHighlights(HL.segment);
  const [story, summary] = await Promise.all([api("/api/story"), api("/api/summary")]);
  $("#portfolio-title").textContent = `Las ${fmtInt(summary.companies)} compañías`;
  $("#story-panel-title").innerHTML = `${fmtInt(story.inactive_30d)} parecen perdidas.<br>Solo ${fmtInt(story.truly_lapsed)} lo están.`;
  await hl;
  renderInactivity(story);
  stateBar(story.states, story.states.ACTIVE + story.states.LAPSED + story.states.NOT_DUE + story.states.INSUFFICIENT_DATA + story.states.IMMATURE);
  const [curve, findings] = await Promise.all([api("/api/retention"), api("/api/findings")]);
  renderCurve(curve);
  renderFindings(findings);
  await renderDecision();
  if (summary.warnings && summary.warnings.length) notice("Advertencias de datos: " + summary.warnings.join(" · "));
}

/* ---------- Panorama highlights: segment slicer, KPIs, slides ---------- */
const HL = { segment: "all", data: null, i: 0, timer: null, playing: true, wired: false };
const HL_DELAY = 9000;
const reduceMotion = () => window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

function countUp(el, to, fmt) {
  const from = Number(el.dataset.v || 0);
  el.dataset.v = to;
  if (reduceMotion() || from === to) { el.textContent = fmt(to); return; }
  const t0 = performance.now(), dur = 650;
  const step = (now) => {
    const k = Math.min(1, (now - t0) / dur), e = 1 - Math.pow(1 - k, 3);
    el.textContent = fmt(from + (to - from) * e);
    if (k < 1) requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
}

async function renderHighlights(segment) {
  const d = await api("/api/highlights?segment=" + encodeURIComponent(segment));
  HL.data = d; HL.segment = d.segment;
  $("#seg-slicer").innerHTML = `<span class="slicer-label">VER</span>` + d.segments.map((s) =>
    `<button type="button" role="radio" data-seg="${esc(s.id)}" aria-checked="${s.id === d.segment}">${esc(s.label)} <small>${fmtInt(s.n)}</small></button>`).join("");
  $("#seg-slicer").querySelectorAll("button[data-seg]").forEach((b) => b.addEventListener("click", () => {
    if (b.dataset.seg === HL.segment) return;
    $("#seg-slicer").querySelectorAll("button").forEach((x) => x.setAttribute("aria-checked", x === b));
    $("#hl-stage").classList.add("is-busy");
    renderHighlights(b.dataset.seg).catch((e) => notice(e.message, true)).finally(() => $("#hl-stage").classList.remove("is-busy"));
  }));
  const k = d.kpis;
  const cells = [
    ["lapse", "Pérdida (LAPSED)", fmtPct(k.lapse_rate, 1), `${fmtInt(k.lapsed)} de ${fmtInt(k.matured)} maduras`, true, k.lapse_rate, (v) => fmtPct(v, 1)],
    ["alarms", "Falsas alarmas del tablero", fmtInt(k.false_alarms), `de ${fmtInt(k.inactive_30d)} “inactivas” a 30 días`, false, k.false_alarms, fmtInt],
    ["unlinked", "Pagos que no se ligan solos", fmtPct(k.q2_not_auto_share, 1), `${fmtInt(k.q2_payments)} pagos · abr–jun`, false, k.q2_not_auto_share, (v) => fmtPct(v, 1)],
    ["hours", "Horas ligando a mano", fmtInt(k.manual_hours_month), "al mes · promedio abr–jun", false, k.manual_hours_month, fmtInt],
    ["contrib", "Contribución 3 meses", fmtMXN(k.contribution_3m), `${fmtInt(k.companies)} compañías`, false, k.contribution_3m, (v) => "MXN " + (v / 1e6).toFixed(2) + "M"],
  ];
  const host = $("#pano-kpis");
  if (host.classList.contains("is-loading")) { host.innerHTML = ""; host.classList.remove("is-loading"); host.removeAttribute("aria-busy"); }
  const stg = $("#hl-stage"); stg.classList.remove("is-loading"); stg.removeAttribute("aria-busy");
  $("#hl-chart").querySelectorAll(".sk-chart, .sk-caption").forEach((x) => x.remove());
  if (!host.children.length) {
    host.innerHTML = cells.map(([id, label, , , acc]) => `<div class="kpi${acc ? " accent" : ""}" data-k="${id}"><span>${esc(label)}</span><strong>—</strong><small></small></div>`).join("");
  }
  cells.forEach(([id, , , sub, , val, fmt]) => {
    const box = host.querySelector(`[data-k="${id}"]`);
    box.querySelector("small").textContent = sub;
    if (val == null) { box.querySelector("strong").textContent = "—"; return; }
    countUp(box.querySelector("strong"), val, fmt);
  });
  $("#hl-range").max = d.slides.length;
  $("#hl-ticks").innerHTML = d.slides.map((sl, i) => `<button type="button" data-i="${i}" title="${esc(sl.kicker)}">${esc(sl.kicker)}</button>`).join("");
  $("#hl-ticks").querySelectorAll("button").forEach((b) => b.addEventListener("click", () => { showSlide(Number(b.dataset.i)); restartTimer(); }));
  wireHighlights();
  showSlide(Math.min(HL.i, d.slides.length - 1), true);
  restartTimer();
}

function slideChart(sl) {
  const el = $("#hl-chart"), c = sl.chart;
  const fmt = c.unit === "pct" ? (v) => fmtPct(v, 0) : c.unit === "mxn" ? (v) => (v < 0 ? "−" : "") + "MXN " + (Math.abs(v) / 1e6).toFixed(2) + "M" : c.unit === "hours" ? (v) => fmtInt(v) + " h" : fmtInt;
  if (c.type === "hbars") return Charts.hbars(el, c.bars, { fmt, left: 190 });
  if (c.type === "bars") return Charts.bars(el, c.bars, { fmt, accentMode: true, valueLabels: true, barMaxWidth: 64, top: 30, bottom: c.xname ? 46 : 30, xName: c.xname, yAxisFmt: c.unit === "pct" ? (v) => Math.round(v * 100) + "%" : undefined });
  if (c.type === "spark") return Charts.spark(el, c.points, { fmt, color: "var(--accent)", width: 3, area: 0.12, valueLabels: true, labelSize: 12, grid: { left: 10, right: 10, top: 34, bottom: 26 }, monthFmt: (m) => (LANG === "en" ? MONTHS_SHORT_EN : MONTHS_SHORT)[Number(m.slice(5)) - 1] });
  if (c.type === "trajectory") return Charts.trajectory(el, c.options, { x: "Mes desde julio 2026", month: "Mes", payback: "se paga · mes {m}" });
  el.innerHTML = "";
}
const MONTHS_SHORT = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"];
const MONTHS_SHORT_EN = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

function showSlide(i, instant) {
  const d = HL.data; if (!d) return;
  const n = d.slides.length;
  HL.i = ((i % n) + n) % n;
  const sl = d.slides[HL.i];
  const stage = $("#hl-stage");
  stage.classList.remove("swap"); void stage.offsetWidth; if (!instant) stage.classList.add("swap");
  $("#hl-index").textContent = `${String(HL.i + 1).padStart(2, "0")} / ${String(n).padStart(2, "0")}`;
  $("#hl-kicker").textContent = sl.kicker;
  const scope = $("#hl-scope");
  scope.className = "stage-scope" + (sl.live ? " live" : "");
  scope.textContent = sl.live ? `En vivo · ${d.segment_label}` : (sl.scope || "");
  $("#hl-value").textContent = sl.value;
  $("#hl-value").classList.toggle("is-long", String(sl.value).length > 7);   // keeps "45% vs 18%" on one line
  $("#hl-note").textContent = sl.value_note || "";
  $("#hl-title").textContent = sl.title;
  $("#hl-body").textContent = sl.body || "";
  $("#hl-cta").onclick = () => {
    HL.playing = false; restartTimer();
    selectTab(sl.tab); runTab(sl.tab);
    if (sl.anchor) setTimeout(() => { const a = document.getElementById(sl.anchor); if (a) a.scrollIntoView({ behavior: "smooth", block: "center" }); }, 350);
  };
  const r = $("#hl-range"); r.value = HL.i + 1;
  r.style.setProperty("--p", (n > 1 ? HL.i / (n - 1) * 100 : 0) + "%");
  $("#hl-ticks").querySelectorAll("button").forEach((b) => b.setAttribute("aria-current", Number(b.dataset.i) === HL.i));
  slideChart(sl);
}

function restartTimer() {
  clearInterval(HL.timer);
  const b = $("#hl-play");
  b.setAttribute("aria-pressed", HL.playing);
  b.setAttribute("aria-label", HL.playing ? "Pausar" : "Reproducir");
  if (HL.playing && !reduceMotion()) HL.timer = setInterval(() => { if (currentTab() === "overview" && !document.hidden) showSlide(HL.i + 1); }, HL_DELAY);
}

function wireHighlights() {
  if (HL.wired) return;
  HL.wired = true;
  $("#hl-prev").addEventListener("click", () => { showSlide(HL.i - 1); restartTimer(); });
  $("#hl-next").addEventListener("click", () => { showSlide(HL.i + 1); restartTimer(); });
  $("#hl-play").addEventListener("click", () => { HL.playing = !HL.playing; restartTimer(); });
  $("#hl-range").addEventListener("input", (e) => { showSlide(Number(e.target.value) - 1); HL.playing = false; restartTimer(); });
  const stage = $("#hl-stage");
  stage.addEventListener("mouseenter", () => clearInterval(HL.timer));
  stage.addEventListener("mouseleave", () => restartTimer());
  stage.tabIndex = 0;
  stage.addEventListener("keydown", (e) => {
    if (e.key === "ArrowRight") { showSlide(HL.i + 1); restartTimer(); }
    if (e.key === "ArrowLeft") { showSlide(HL.i - 1); restartTimer(); }
  });
}

async function renderDecision() {
  const [plan, decision] = await Promise.all([api("/api/experiment/retention"), api("/api/decision")]);
  $("#decision-sample").textContent = `${fmtInt(plan.treatment_count)} / ${fmtInt(plan.control_count)}`;
  $("#decision-sample-note").textContent = plan.historical
    ? "personas por grupo en el plan histórico disponible; no se ha ejecutado la intervención."
    : "personas por grupo en la asignación actual.";
  const af = decision.financial.options["A+F"], c = decision.financial.options.C;
  $("#invest-af-12").textContent = fmtSignedMXN(af.net_12m);
  $("#invest-af-24").textContent = fmtSignedMXN(af.net_24m);
  $("#invest-c-12").textContent = fmtSignedMXN(c.net_12m);
  $("#invest-c-24").textContent = fmtSignedMXN(c.net_24m);
  $("#invest-assumption").textContent = decision.financial.assumption_note;
  const used = decision.capacity.total, limit = decision.capacity.limits, left = decision.capacity.left;
  const quarter = Object.entries(decision.capacity.plan);
  const q3 = quarter.find(([name]) => name.startsWith("Q3"))?.[1] || {};
  const q4 = quarter.find(([name]) => name.startsWith("Q4"))?.[1] || {};
  const stage1Weeks = Object.entries(q3.eng_weeks || {});
  const stage2Weeks = Object.entries(q4.eng_weeks || {});
  $("#capacity-eng-used").textContent = fmtInt(used.eng_weeks);
  $("#capacity-eng-limit").textContent = fmtInt(limit.eng_weeks);
  $("#capacity-q3").textContent = `${fmtInt(decision.capacity.per_quarter[quarter.find(([name]) => name.startsWith("Q3"))?.[0]]?.eng_weeks)} sem.`;
  $("#capacity-q4").textContent = `${fmtInt(decision.capacity.per_quarter[quarter.find(([name]) => name.startsWith("Q4"))?.[0]]?.eng_weeks)} sem.`;
  $("#capacity-a1").textContent = fmtInt(stage1Weeks.find(([name]) => name.startsWith("A stage 1"))?.[1]);
  $("#capacity-f").textContent = fmtInt(stage1Weeks.find(([name]) => name.startsWith("F ("))?.[1]);
  $("#capacity-stage2").textContent = fmtInt(stage2Weeks.find(([name]) => name.startsWith("A stage 2"))?.[1]);
  $("#capacity-design").textContent = `${fmtInt(used.designer_weeks)} / ${fmtInt(limit.designer_weeks)} sem.`;
  $("#capacity-cs").textContent = `${fmtInt(used.cs_hours)} / ${fmtInt(limit.cs_hours)} h`;
  $("#capacity-external").textContent = `${fmtMXN(used.external_mxn)} / ${fmtMXN(limit.external_mxn)}`;
  $("#capacity-buffer").textContent = `${fmtInt(left.eng_weeks)} sem.`;
}

const STORY_SEGMENTS = [
  ["ACTIVE", "Siguen activas", "still_active", "var(--series-1)"],
  ["NOT_DUE", "Sin vencimientos", "not_due", "var(--series-3)"],
  ["INSUFFICIENT_DATA", "Clara no puede verlas", "insufficient_data", "var(--series-4)"],
  ["LAPSED", "Pérdida (LAPSED)", "truly_lapsed", "var(--series-2)"],
];
function renderInactivity(story) {
  const total = story.inactive_30d || 1, W = 1000, H = 58;
  let x = 0;
  const rects = STORY_SEGMENTS.map(([state, label, key]) => {
    const value = story[key] || 0, width = value / total * W, start = x; x += width;
    return `<rect class="story-segment ${state.toLowerCase()}" x="${start}" y="0" width="${Math.max(0, width)}" height="${H}" data-state="${state}" tabindex="0" role="button" aria-label="${esc(label)}: ${fmtInt(value)} compañías"><title>${esc(label)} · ${fmtInt(value)} · ${fmtPct(value / total, 1)}</title></rect>`;
  }).join("");
  const legend = STORY_SEGMENTS.map(([state,label,key]) => `<button class="story-legend-item ${state.toLowerCase()}" data-state="${state}"><i></i><span>${esc(label)}</span><strong>${fmtInt(story[key] || 0)}</strong><small>${fmtPct((story[key] || 0) / total,1)}</small></button>`).join("");
  $("#inactivity-chart").innerHTML = `<div class="story-bar-total"><strong>${fmtInt(total)}</strong><span>sin pago en<br>30 días</span></div><svg class="story-bar" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" role="img" aria-label="${fmtInt(total)} compañías sin pagos recientes, separadas por estado">${rects}</svg>`;
  $("#inactivity-chart").querySelectorAll("[data-state]").forEach((button) => {
    button.addEventListener("click", () => openReviewState(button.dataset.state));
    button.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); openReviewState(button.dataset.state); } });
  });
  $("#inactivity-legend").innerHTML = legend;
  $("#inactivity-legend").querySelectorAll("button[data-state]").forEach((button) => button.addEventListener("click", () => openReviewState(button.dataset.state)));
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
  const legend = STATES.map((s) => `<button class="legend-state" data-state="${s}">${svgBox(STATE_COLOR[s])}<span>${STATE_NAMES[s]}</span><strong>${fmtInt(st[s] || 0)}</strong></button>`).join("");
  $("#state-bar").innerHTML = `<svg viewBox="0 0 ${W} ${H}" width="100%" height="${H}" preserveAspectRatio="none" role="img" aria-label="Companies by retention state">${segs}</svg><div class="legend">${legend}</div>`;
  $("#state-bar svg").addEventListener("mousemove", (e) => {
    const r = e.target.closest("rect"); if (!r) return hideTip();
    showTip(e, `<strong>${r.dataset.s}</strong><br>${fmtInt(r.dataset.v)} companies · ${fmtPct(r.dataset.v / n, 1)}`);
  });
  $("#state-bar svg").addEventListener("mouseleave", hideTip);
  $("#state-bar").querySelectorAll(".legend-state").forEach((button) => button.addEventListener("click", () => openReviewState(button.dataset.state)));
}

/* Line chart: series = [{name, color, dash, points:[[x,y],...]}], y in percent. */
function lineChart(el, series, opts) {
  // ECharts (charts.js): one y-scale, crosshair tooltip, legend in each line's own color.
  Charts.lines(el, series, { ...opts, xLabel: opts.xLabel || "Periodo", yMax: opts.yMax != null ? opts.yMax : 100 });
}

let RETENTION_DATA = null;
function renderCurve(data = RETENTION_DATA) {
  if (!data) return;
  RETENTION_DATA = data;
  const mode = $("#curve-mode") ? $("#curve-mode").value : "offer";
  const pooled = data.pooled || {};
  const values = (key) => Object.entries(pooled[key] || {}).map(([x, y]) => [Number(x), Number(y)]).sort((a,b) => a[0] - b[0]);
  let series, note, marker;
  if (mode === "window") {
    series = [
      { name: "Sin oferta · pago en 30 días", color: "var(--series-2)", points: values("no_offer_30d") },
      { name: "Sin oferta · pago en 60 días", color: "var(--series-1)", points: values("no_offer_60d") },
    ];
    note = "Al contar una ventana de 60 días, se reduce el falso abandono de quienes pagan cada dos meses.";
  } else if (mode === "dashboard") {
    series = [
      { name: "Dashboard · 30 días", color: "var(--series-2)", dash: true, points: values("dashboard_average_30d") },
      { name: "Sin oferta · ventana 60 días", color: "var(--series-1)", points: values("no_offer_60d") },
    ];
    note = "La línea del dashboard promedia cohortes distintas según el periodo completado; es una referencia descriptiva, no una comparación causal.";
  } else {
    series = [
      { name: "FIN0_120 · 30 días", color: "var(--series-2)", points: values("offer_30d") },
      { name: "Sin oferta · 30 días", color: "var(--series-1)", points: values("no_offer_30d") },
    ];
    note = "La caída coincide con el fin de la oferta de 120 días. Es una asociación descriptiva; no demuestra por sí sola que la oferta causara el abandono.";
    marker = 5;
  }
  lineChart($("#curve"), series, { label: "Retención por periodo desde el alta", xStep: 2, markerX: marker, markerLabel: "Fin de oferta" });
  $("#curve-note").textContent = note;
}

function renderFindings(list) {
  $("#findings").innerHTML = (list || []).map((f) =>
    `<div class="finding"><span class="num">${esc(f.number)}</span><strong>${esc(f.title)}</strong><div class="muted">${esc(f.detail)}</div></div>`).join("");
}

/* ---------- data quality ---------- */
async function renderQuality() {
  const q = await api("/api/data-quality");
  const c = q.coverage;
  const sources = Object.entries(c.by_source || {});
  const cards = [
    ["Registros de cobertura", fmtInt(c.rows), "periodos reportados por fuente"],
    ["Sin registro de cobertura", fmtInt(c.without_records), "compañías sin filas en data_coverage.csv"],
    ["Advertencias", fmtInt(q.warning_count), "valores no interpretados o referencias huérfanas"],
  ];
  let html = `<div class="quality-kpis">${cards.map(([a,b,d]) => `<div class="quality-kpi"><span>${esc(a)}</span><strong>${b}</strong><small>${esc(d)}</small></div>`).join("")}</div>`;
  html += `<div class="quality-layout"><article class="panel"><div class="panel-head"><div><p class="eyebrow">FUENTES</p><h2>Visibilidad por origen</h2></div></div>
    <p class="muted">Los conteos son filas de cobertura; una compañía puede aparecer más de una vez por periodo.</p>
    ${table(sources.map(([source, counts]) => ({ source, ...counts })), ["source", "companies", "complete", "partial", "disconnected", "period_from", "period_to"], { format: { period_from: (v) => v || "Sin fecha", period_to: (v) => v || "Sin fecha" } })}
    <div class="coverage-key"><span><i class="coverage-complete"></i>Completa</span><span><i class="coverage-partial"></i>Parcial</span><span><i class="coverage-disconnected"></i>Desconectada</span></div></article>
    <article class="panel table-panel"><div class="panel-head"><div><p class="eyebrow">INGESTA</p><h2>Tamaño del paquete</h2></div></div>${table(q.tables, ["name", "rows"])}</article></div>`;
  const emptyFields = Object.entries(q.empty_critical_fields || {}).map(([field, n]) => `${field}: ${n} valor(es) vacío(s)`);
  if (q.warnings.length || q.unknown_statuses.length || emptyFields.length) {
    const warnings = q.warnings.concat(q.unknown_statuses.map((x) => `Estado de cobertura no reconocido: ${x}`), emptyFields);
    html += `<article class="warning-list"><p class="eyebrow">REVISAR ANTES DE INTERPRETAR</p><ul>${warnings.map((w) => `<li>${esc(w)}</li>`).join("")}</ul></article>`;
  } else {
    html += `<p class="quality-ok">Sin advertencias de carga en este conjunto.</p>`;
  }
  $("#quality-view").innerHTML = html;
}

/* ---------- retention experiment ---------- */
const experimentKey = () => `billpay:experiment:${DS}`;
const readExperimentLog = () => { try { return JSON.parse(localStorage.getItem(experimentKey()) || "{}"); } catch (_) { return {}; } };
const storeExperimentLog = (value) => { try { localStorage.setItem(experimentKey(), JSON.stringify(value)); return true; } catch (_) { return false; } };
async function renderExperiment() {
  const plan = await api("/api/experiment/retention");
  const log = readExperimentLog();
  const actor = (() => { try { return localStorage.getItem("billpay:operator") || ""; } catch (_) { return ""; } })();
  const participantRows = plan.participants.map((p, i) => {
    const item = log[p.company_id] || {};
    return { ...p, contact: item.contact || "Pendiente", adopted: item.adopted || "Sin registrar",
      outcome: item.outcome || "Sin seguimiento", updated_at: item.updated_at || "" };
  });
  const summary = `<div class="experiment-summary"><div><span>MUESTRA ELEGIBLE</span><strong>${fmtInt(plan.eligible_count)}</strong></div><div><span>INTERVENCIÓN</span><strong>${fmtInt(plan.treatment_count)}</strong><small>Plantilla UUID a día 30</small></div><div><span>CONTROL</span><strong>${fmtInt(plan.control_count)}</strong><small>Onboarding habitual</small></div><div class="balance-mark"><span>DESBALANCE</span><strong>${fmtInt(plan.difference)}</strong><small>participantes</small></div></div>`;
  const pr = plan.prospective;
  const powerNote = pr ? `<div class="power-note"><div><span>COHORTE REAL (PROSPECTIVA)</span><strong>${fmtInt(pr.enrolled_per_quarter)}</strong><small>medianas nuevas por trimestre (${esc(pr.new_mid_per_month)} al mes, ${esc(pr.window_months[0])} a ${esc(pr.window_months[pr.window_months.length - 1])})</small></div><div><span>POR BRAZO</span><strong>${fmtInt(pr.per_arm)}</strong><small>compañías</small></div><div><span>EFECTO MÍNIMO DETECTABLE</span><strong>${esc(pr.min_detectable_pp)} pp</strong><small>en retención a 60 días, sobre una base de pérdida de ${fmtPct(pr.baseline_lapse_mid, 1)} (80% de potencia, 5%)</small></div><p><strong>Qué implica:</strong> un trimestre no alcanza para medir retención con confianza. La lectura principal es el indicador temprano (pagos que se ligan solos y adopción de la plantilla UUID), y la retención a 60 días se sigue durante dos trimestres.</p></div>` : "";
  const protocol = `<article class="protocol panel"><div class="panel-head"><div><p class="eyebrow">PROTOCOLO</p><h2>Una intervención, un resultado medible.</h2></div><span class="panel-index">F</span></div><div class="protocol-columns"><div><h3>Tratamiento</h3><p>Customer Success acompaña a la compañía a migrar a la plantilla de pago masivo con UUID en el día 30.</p></div><div><h3>Control</h3><p>Continúa con el onboarding habitual. No se retrasa ni se retira ninguna función disponible.</p></div><div><h3>Resultado primario</h3><p>Retención a 60 días desde la asignación. Reportar también adopción de UUID y conciliación automática.</p></div></div><ol class="criteria">${plan.criteria.map((x) => `<li>${esc(x)}</li>`).join("")}</ol></article>`;
  const logTable = participantRows.length ? `<div class="experiment-toolbar"><label>Responsable <input id="experiment-actor" value="${esc(actor)}" maxlength="80" placeholder="Nombre o iniciales"></label><button class="btn btn-dark" id="experiment-export">Exportar registro CSV</button></div><div class="table-wrap experiment-table">${table(participantRows, ["company_id", "arm", "finance_team_size", "payments_first_30d", "single_share_first_30d", "contact", "adopted", "outcome", "updated_at"], { format: { single_share_first_30d: (v) => fmtPct(v, 0), arm: (v) => `<span class="arm-tag ${esc(v)}">${v === "treatment" ? "Intervención" : "Control"}</span>`, contact: (v, r) => `<select class="exp-field" data-field="contact" data-i="${participantRows.indexOf(r)}"><option ${v === "Pendiente" ? "selected" : ""}>Pendiente</option><option ${v === "Contactada" ? "selected" : ""}>Contactada</option><option ${v === "Sin respuesta" ? "selected" : ""}>Sin respuesta</option></select>`, adopted: (v, r) => `<select class="exp-field" data-field="adopted" data-i="${participantRows.indexOf(r)}"><option ${v === "Sin registrar" ? "selected" : ""}>Sin registrar</option><option ${v === "Sí" ? "selected" : ""}>Sí</option><option ${v === "No" ? "selected" : ""}>No</option></select>`, outcome: (v, r) => `<select class="exp-field" data-field="outcome" data-i="${participantRows.indexOf(r)}"><option ${v === "Sin seguimiento" ? "selected" : ""}>Sin seguimiento</option><option ${v === "Retenida" ? "selected" : ""}>Retenida</option><option ${v === "No retenida" ? "selected" : ""}>No retenida</option></select>` }})}</div>` : `<div class="empty-state"><strong>No hay compañías elegibles en este conjunto.</strong><span>La muestra requiere compañías IMMATURE, equipo financiero de 3+, pagos SINGLE en sus primeros 30 días y actividad en junio de 2026.</span></div>`;
  $("#experiment-view").innerHTML = `<div class="historical-note"><span>!</span><p><strong>Plan de muestra histórica, no resultado causal.</strong> El paquete termina el 5 de julio de 2026. Usa la asignación como ejemplo de balance; para ejecutar un experimento nuevo, aplique estos criterios a una cohorte prospectiva y defina su fecha de inicio.</p></div>${summary}${powerNote}${protocol}<article class="panel sample-panel"><div class="panel-head"><div><p class="eyebrow">SEGUIMIENTO OPERATIVO</p><h2>Registro de participantes</h2></div><span class="muted">Se guarda en este navegador</span></div>${logTable}</article>`;
  const actorInput = $("#experiment-actor");
  if (actorInput) actorInput.addEventListener("change", () => { try { localStorage.setItem("billpay:operator", actorInput.value.trim()); } catch (_) {} });
  $("#experiment-view").querySelectorAll(".exp-field").forEach((el) => el.addEventListener("change", () => {
    const p = plan.participants[+el.dataset.i]; const current = readExperimentLog();
    current[p.company_id] = { ...(current[p.company_id] || {}), [el.dataset.field]: el.value,
      updated_at: new Date().toISOString(), actor: actorInput ? actorInput.value.trim() : "" };
    if (!storeExperimentLog(current)) notice("No se pudo guardar en este navegador. Exporte el registro antes de salir.", true);
    else { const cell = el.closest("tr").querySelector("td:last-child"); cell.textContent = current[p.company_id].updated_at.slice(0, 10); }
  }));
  const exportButton = $("#experiment-export");
  if (exportButton) exportButton.addEventListener("click", () => {
    const current = readExperimentLog();
    const cols = ["company_id", "arm", "activated_at", "finance_team_size", "payments_first_30d", "single_share_first_30d", "contact", "adopted", "outcome", "actor", "updated_at"];
    const lines = [cols.join(",")].concat(plan.participants.map((p) => {
      const x = current[p.company_id] || {};
      return cols.map((k) => csvCell(k === "arm" && p[k] === "treatment" ? "INTERVENCION" : k === "arm" ? "CONTROL" : p[k] !== undefined ? p[k] : x[k] || "")).join(",");
    }));
    download("experimento_retencion.csv", lines.join("\n"));
  });
}

/* ---------- review ---------- */
let REVIEW = [];
let REVIEW_PAGE = 0;
const PAGE_SIZE = 50;
const CHANNEL_NAMES = { ACCOUNTANT: "Contador", SALES: "Ventas", SELF_SERVE: "Autoservicio" };
async function populateCompanyList() {
  const rows = await api("/api/review");
  const list = $("#company-list");
  if (list && !list.options.length) list.innerHTML = rows.map((r) => `<option value="${esc(r.company_id)}"></option>`).join("");
}
async function renderReview() {
  REVIEW = await api("/api/review");
  $("#review-total-label").textContent = `${fmtInt(REVIEW.length)} COMPAÑÍAS`;
  const list = $("#company-list");
  if (list && !list.options.length) list.innerHTML = REVIEW.map((r) => `<option value="${esc(r.company_id)}"></option>`).join("");
  const sel = $("#f-state");
  if (sel.options.length === 1) STATES.forEach((s) => sel.add(new Option(STATE_NAMES[s], s)));
  const channels = $("#f-channel");
  if (channels && channels.options.length === 1) [...new Set(REVIEW.map((r) => r.acquisition_channel).filter(Boolean))].sort().forEach((c) => channels.add(new Option(CHANNEL_NAMES[c] || c, c)));
  REVIEW_PAGE = 0;
  drawReview();
}
async function openReviewState(state) {
  selectTab("review");
  if (!REVIEW.length) await renderReview();
  $("#f-state").value = state;
  REVIEW_PAGE = 0;
  drawReview();
}
function drawReview() {
  const q = $("#f-search").value.trim().toUpperCase();
  const s = $("#f-state").value, o = $("#f-offer").value;
  const ch = $("#f-channel").value, size = $("#f-size").value, sort = $("#f-sort").value;
  const rows = REVIEW.filter((r) => (!q || r.company_id.includes(q)) && (!s || r.retention_state === s) &&
    (!o || (o === "-" ? !r.offer_code : r.offer_code === o)) && (!ch || r.acquisition_channel === ch) &&
    (!size || (size === "mid" ? Number(r.finance_team_size || 0) >= 3 : Number(r.finance_team_size || 0) <= 2)));
  if (sort === "contribution") rows.sort((a,b) => Number(b.contribution_3m_mxn || 0) - Number(a.contribution_3m_mxn || 0));
  else if (sort === "billpay") rows.sort((a,b) => Number(b.billpay_share_3m || 0) - Number(a.billpay_share_3m || 0));
  else if (sort === "unlinked") rows.sort((a,b) => Number(b.not_auto_matched_share_3m || 0) - Number(a.not_auto_matched_share_3m || 0));
  else rows.sort((a,b) => a.company_id.localeCompare(b.company_id));
  const pageCount = Math.max(1, Math.ceil(rows.length / PAGE_SIZE));
  REVIEW_PAGE = Math.min(REVIEW_PAGE, pageCount - 1);
  const start = REVIEW_PAGE * PAGE_SIZE;
  const shown = rows.slice(start, start + PAGE_SIZE);
  $("#review-count").textContent = `${fmtInt(rows.length)} compañías · página ${REVIEW_PAGE + 1} de ${pageCount}`;
  $("#review-page").textContent = rows.length ? `${fmtInt(start + 1)}–${fmtInt(start + shown.length)} de ${fmtInt(rows.length)}` : "Sin resultados";
  $("#review-prev").disabled = REVIEW_PAGE === 0;
  $("#review-next").disabled = REVIEW_PAGE >= pageCount - 1;
  $("#review-table").innerHTML = table(shown,
    ["company_id", "retention_state", "billpay_share_3m", "not_auto_matched_share_3m", "contribution_3m_mxn", "acquisition_channel", "offer_code"],
    { num: ["billpay_share_3m", "not_auto_matched_share_3m", "contribution_3m_mxn"], rowClass: "clickable", format: {
      retention_state: stateCell,
      billpay_share_3m: (v) => fmtPct(v, 1),
      not_auto_matched_share_3m: (v) => fmtPct(v, 1),
      contribution_3m_mxn: (v) => fmtMXN(v),
      acquisition_channel: (v) => esc(CHANNEL_NAMES[v] || v),
    } }).replace(/^<table>|<\/table>$/g, "");
  $("#review-table").onclick = (e) => { const tr = e.target.closest("tr[data-i]"); if (tr) openCompany(shown[+tr.dataset.i].company_id); };
}

/* ---------- company ---------- */
function openCompany(cid) {
  selectTab("company");
  $("#company-id").value = cid;
  renderCompany(cid);
}
function companyTrend(months) {
  // Two charts, one scale each (never a dual axis), drawn after the HTML is in the page.
  if (!(months || []).length) return '<p class="muted">No hay actividad mensual para mostrar.</p>';
  return `<p class="chart-title">Pagos liquidados por mes</p><div class="echart-box h190" id="trend-paid"></div><p class="chart-title">% de pagos que no se ligaron solos</p><div class="echart-box h150" id="trend-unlinked"></div>`;
}
function drawCompanyTrend(months) {
  const rows = (months || []).slice(-12);
  if (!rows.length || !$("#trend-paid")) return;
  Charts.bars($("#trend-paid"), rows.map((r) => ({ label: r.month.slice(2), value: Number(r.settled || 0), title: `${fmtInt(r.settled)} pagos liquidados` })), { seriesName: "Pagos liquidados", color: "var(--series-1)", minInterval: 1 });
  Charts.bars($("#trend-unlinked"), rows.map((r) => ({ label: r.month.slice(2), value: r.not_auto_matched_pct == null || !Number(r.settled) ? 0 : Number(r.not_auto_matched_pct), title: r.not_auto_matched_pct == null || !Number(r.settled) ? "sin pagos" : `${Number(r.not_auto_matched_pct).toFixed(0)}% de ${fmtInt(r.settled)} pagos` })), { seriesName: "Sin auto-match", color: "var(--series-2)", yMax: 100, yAxisFmt: "{value}%", threshold: 20, thresholdLabel: "20%" });
}

async function renderCompany(cid) {
  CURRENT_CID = cid;
  const chipCompany = $("#chip-company"); if (chipCompany) chipCompany.hidden = false;
  const out = $("#company-out");
  out.innerHTML = '<div class="loading-line">Leyendo ficha y actividad…</div>';
  try {
    const d = await api("/api/company/" + encodeURIComponent(cid));
    if (d.known === false) { out.innerHTML = `<div class="notice error">${esc(d.message)}</div>`; return; }
    const r = d.review || {};
    const profile = d.profile || {};
    const metrics = [
      ["Uso de BillPay", fmtPct(r.billpay_share_3m, 1), "de lo pagado en el trimestre"],
      ["Sin auto-match", fmtPct(r.not_auto_matched_share_3m, 1), "de los pagos liquidados"],
      ["Contribución", fmtMXN(r.contribution_3m_mxn), "últimos tres meses"],
      ["Último pago", d.last_settled_payment ? esc(d.last_settled_payment.created_at.slice(0,10)) : "Sin pagos", d.last_settled_payment ? `${d.last_settled_payment.days_before_now} ${d.last_settled_payment.days_before_now === 1 ? "día" : "días"} antes del corte` : "en el paquete"],
    ];
    const introStory = (d.story || []).slice(0, 2).map((line) => `<p>${esc(line)}</p>`).join("");
    let html = `<section class="company-hero"><div><p class="eyebrow">FICHA DE CUENTA ${INTERVIEWS[cid] ? `<span>/</span> ENTREVISTA ${INTERVIEWS[cid]}` : ""}</p><div class="company-title-line"><h2>${esc(cid)}</h2>${stateCell(r.retention_state)}</div><p class="company-meta">${esc(CHANNEL_NAMES[profile.acquisition_channel] || profile.acquisition_channel || "Canal sin dato")} · ${esc(profile.industry || "Industria no reportada")} · equipo financiero ${esc(profile.finance_team_size == null ? "s/d" : profile.finance_team_size)}</p></div><div class="company-tell">${introStory}</div></section>`;
    html += `<section class="company-kpis">${metrics.map(([label,value,sub]) => `<div><span>${label}</span><strong>${value}</strong><small>${esc(sub)}</small></div>`).join("")}</section>`;
    html += `<div class="company-columns"><div><article class="panel company-activity"><div class="panel-head"><div><p class="eyebrow">ACTIVIDAD</p><h2>Pagos y conciliación</h2></div><span>últimos 12 meses</span></div>${companyTrend(d.months)}</article><article class="panel rule-panel"><p class="eyebrow">POR QUÉ TIENE ESTE ESTADO</p><h2>Las reglas de estado</h2><ul class="rule-list">${(r.reasons || []).map((x) => `<li>${esc(x)}</li>`).join("")}</ul></article></div><aside class="company-aside"><article class="panel profile-panel"><p class="eyebrow">CONTEXTO</p><h2>Perfil operativo</h2>${kv({ "Tamaño": profile.employee_band, "Oferta": profile.offer_code || "Sin oferta", "ERP": profile.erp_type, "Canal": CHANNEL_NAMES[profile.acquisition_channel] || profile.acquisition_channel })}</article><article class="panel risk-panel" id="company-risk"></article><article class="ai-panel"><div class="ai-orb" aria-hidden="true">✳</div><p class="eyebrow">COPILOTO DE CUENTA</p><h2>Entender esta historia</h2><p>Una explicación breve basada en las reglas, las métricas y la actividad de esta ficha.</p><textarea id="copilot-question" rows="2" maxlength="600" placeholder="Pregunta opcional sobre esta cuenta…"></textarea><button class="btn btn-dark" id="copilot-explain" type="button">Explicar esta ficha <span>↗</span></button><div id="copilot-answer" class="copilot-answer" aria-live="polite"></div><small id="copilot-status-note"></small></article></aside></div>`;
    html += `<details class="rule-detail"><summary>Ver el detalle mes a mes y cobertura de datos</summary><div class="detail-content"><div class="table-wrap">${table(d.months || [], ["month", "settled", "rejected", "settled_mxn", "not_auto_matched_pct", "obligations_due", "contribution_mxn"], { format: { settled_mxn: (v) => fmtMXN(v), contribution_mxn: (v) => fmtMXN(v), not_auto_matched_pct: (v) => fmtPct(v/100,1) } })}</div>${d.coverage && d.coverage.length ? `<h3>Periodos de cobertura</h3><div class="table-wrap">${table(d.coverage)}</div>` : ""}</div></details>`;
    html += `<div class="company-suggestions" id="sugg"><p class="loading-line">Cargando propuestas de conciliación…</p></div>`;
    out.innerHTML = html;
    const copilotStatus = await api("/api/copilot/status").catch(() => ({ enabled: false }));
    const explainButton = $("#copilot-explain");
    const statusNote = $("#copilot-status-note");
    if (!copilotStatus.enabled) {
      explainButton.disabled = true;
      statusNote.textContent = "Para activar esta función, configura OPENAI_API_KEY en el servidor.";
    } else {
      statusNote.textContent = `Motor: ${copilotStatus.model}. Solo se envían datos de esta ficha cuando lo solicitas.`;
      explainButton.addEventListener("click", () => explainCompany(cid));
    }
    drawCompanyTrend(d.months);
    renderCompanyRisk(cid); renderSuggestions(cid);
  } catch (e) {
    out.innerHTML = `<div class="notice error">${esc(e.message)}</div>`;
  }
}
async function explainCompany(cid) {
  const button = $("#copilot-explain"), answer = $("#copilot-answer");
  button.disabled = true; button.textContent = "Preparando explicación…";
  answer.textContent = "La ficha se envía de forma segura desde el servidor. Esto puede tomar unos segundos.";
  try {
    const question = $("#copilot-question").value.trim();
    const qs = [DS === "default" ? "" : `ds=${encodeURIComponent(DS)}`, LANG === "en" ? "lang=en" : ""].filter(Boolean).join("&");
    const url = "/api/copilot/explain" + (qs ? "?" + qs : "");
    const response = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ company_id: cid, question }) });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "No se pudo explicar la ficha.");
    answer.textContent = data.answer;
    $("#copilot-status-note").textContent = `Explicación generada con ${data.model}. Verifica cifras y decisiones en las reglas deterministas.`;
  } catch (error) { answer.textContent = error.message; }
  finally { button.disabled = false; button.innerHTML = 'Explicar de nuevo <span>↗</span>'; }
}
async function renderSuggestions(cid) {
  const el = $("#sugg");
  try {
    const d = await api("/api/suggestions/" + encodeURIComponent(cid));
    const rows = (d.payments || []).filter((p) => p.link_status !== "LINKED_AUTO").map((p) => {
      const top = (p.suggestions || [])[0] || {};
      return { payment_id: p.payment_id, created_at: p.created_at, amount: p.amount, origin: p.origin, provider: p.provider,
        link_status: p.link_status, current_link: p.current_link || "", suggested: top.obligation_ids || "—",
        kind: top.kind || "", confidence: top.confidence || "NONE", reason: top.reason || "sin candidata", agrees: top.agrees_with_current_link || "" };
    }).sort((a, b) => (a.link_status === "UNLINKED" ? 0 : 1) - (b.link_status === "UNLINKED" ? 0 : 1) || (a.created_at < b.created_at ? 1 : -1));
    const s = d.summary || {};
    if (!rows.length) { el.innerHTML = "<h2>Conciliación</h2><p class='muted'>Todos los pagos liquidados de esta compañía se ligaron automáticamente.</p>"; return; }
    const auditKey = `billpay:links:${DS}:${cid}`;
    const readAudit = () => { try { return JSON.parse(localStorage.getItem(auditKey) || "{}"); } catch (_) { return {}; } };
    const audit = readAudit();
    let savedActor = "";
    try { savedActor = localStorage.getItem("billpay:operator") || ""; } catch (_) {}
    const cols = ["payment_id", "created_at", "amount", "origin", "provider", "link_status", "current_link", "suggested", "kind", "confidence", "reason"];
    const shown = ["payment_id", "created_at", "amount", "link_status", "suggested", "confidence", "decision", "reason", "origin", "provider", "current_link", "kind"];
    const LINK_NAMES = { UNLINKED: "Sin ligar", LINKED_MANUALLY: "Ligado a mano", LINKED_AUTO: "Ligado solo" };
    const KIND_NAMES = { EXACT: "Monto exacto", COMBO: "Varias facturas", PARTIAL: "Parcial", partial: "Parcial" };
    const CONF_NAMES = { HIGH: "Alta", MEDIUM: "Media", LOW: "Baja", NONE: "Sin candidata" };
    el.innerHTML = `<h2>Revisar propuestas de conciliación</h2>
      <p class="muted">${fmtInt(s.unlinked_payments)} pagos sin ligar; ${fmtInt(s.unlinked_with_high)} con confianza alta. La sugerencia orienta la revisión, no modifica pagos.</p>
      <div class="audit-toolbar"><label>Responsable <input id="audit-actor" maxlength="80" value="${esc(savedActor)}" placeholder="Nombre o iniciales"></label><button class="btn btn-dark" id="sugg-export">Exportar bitácora CSV</button><span>Las decisiones se guardan en este navegador.</span></div>
      <div class="table-wrap suggestions-table">${table(rows, shown, {
        num: ["amount"],
        cellClass: { reason: "wrap", decision: "decision-cell" },
        format: { amount: (v) => fmtInt(v), confidence: (v) => `<span class="badge ${esc(v)}">${esc(CONF_NAMES[v] || v)}</span>`,
          link_status: (v) => esc(LINK_NAMES[v] || v), kind: (v) => esc(KIND_NAMES[v] || v),
          suggested: (v, r) => esc(v) + (r.agrees === "Y" ? ' <span class="badge HIGH">= cliente</span>' : r.agrees === "N" ? ' <span class="badge LOW">difiere</span>' : ""),
          decision: (v, r) => { const a = audit[r.payment_id] || {}; const reasons = ["Seleccionar motivo", "Coincidencia confirmada", "Importe distinto", "Factura equivocada", "Sin evidencia suficiente", "Otro"]; return r.link_status === "UNLINKED" && r.suggested !== "—" ? `<span class="row-actions"><button class="btn btn-small" data-a="ok">Aceptar</button><button class="btn btn-small btn-quiet" data-a="no">Rechazar</button></span><select class="audit-reason" data-r="1" aria-label="Motivo de decisión">${reasons.map((x) => `<option ${a.reason === x ? "selected" : ""}>${esc(x)}</option>`).join("")}</select><small class="audit-stamp">${esc(a.decision || "Pendiente")}${a.updated_at ? ` · ${esc(a.updated_at.slice(0, 10))}` : ""}</small>` : ""; } },
      })}</div>`;
    el.querySelectorAll("tbody tr").forEach((tr, i) => {
      const state = audit[rows[i].payment_id];
      if (state && state.decision === "ACEPTADA") tr.classList.add("accepted");
      if (state && state.decision === "RECHAZADA") tr.classList.add("rejected");
    });
    const actorInput = $("#audit-actor");
    if (actorInput) actorInput.addEventListener("change", () => { try { localStorage.setItem("billpay:operator", actorInput.value.trim()); } catch (_) {} });
    el.querySelector("tbody").onclick = (e) => {
      const b = e.target.closest("button[data-a]"); if (!b) return;
      const tr = b.closest("tr"); const i = +tr.dataset.i;
      const current = readAudit();
      current[rows[i].payment_id] = { decision: b.dataset.a === "ok" ? "ACEPTADA" : "RECHAZADA",
        reason: tr.querySelector(".audit-reason")?.value || "", actor: actorInput ? actorInput.value.trim() : "", updated_at: new Date().toISOString() };
      try { localStorage.setItem(auditKey, JSON.stringify(current)); } catch (_) { notice("No se pudo guardar en este navegador. Exporte la bitácora antes de salir.", true); }
      tr.className = current[rows[i].payment_id].decision === "ACEPTADA" ? "accepted" : "rejected";
      const stamp = tr.querySelector(".audit-stamp"); if (stamp) stamp.textContent = `${current[rows[i].payment_id].decision} · ${current[rows[i].payment_id].updated_at.slice(0, 10)}`;
    };
    el.querySelector("tbody").onchange = (e) => {
      const control = e.target.closest(".audit-reason"); if (!control) return;
      const tr = control.closest("tr"), row = rows[+tr.dataset.i], current = readAudit();
      current[row.payment_id] = { ...(current[row.payment_id] || {}), reason: control.value,
        actor: actorInput ? actorInput.value.trim() : "", updated_at: new Date().toISOString() };
      try { localStorage.setItem(auditKey, JSON.stringify(current)); } catch (_) { notice("No se pudo guardar en este navegador. Exporte la bitácora antes de salir.", true); }
    };
    $("#sugg-export").onclick = () => {
      const current = readAudit(); const headers = cols.concat(["decision", "reviewed_by", "reviewed_at"]);
      const headersWithReason = headers.concat(["decision_reason"]);
      const lines = [headersWithReason.join(",")].concat(rows.map((r) => {
        const a = current[r.payment_id] || {};
        return cols.map((c) => csvCell(r[c])).concat([csvCell(a.decision || "PENDIENTE"), csvCell(a.actor || ""), csvCell(a.updated_at || ""), csvCell(a.reason || "")]).join(",");
      }));
      download(`${cid}_bitacora_conciliacion.csv`, lines.join("\n"));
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
  // The action CS takes goes right after the company: it is the point of the list.
  const cols = ["company_id", "suggested_action", "contribution_3m_mxn", "unlinked_q2", "unlinked_q1", "est_minutes_month", "risk_flags", "finance_team_size", "employee_band", "main_provider", "erp_type", "unlinked_count_q2", "bulk_per_file_q1", "bulk_per_file_q2", "open_suggestions_high"];
  const pct = (v) => (v == null || v === "" ? "–" : (Number(v) <= 1 ? fmtPct(v) : Number(v).toFixed(0) + "%"));
  $("#atrisk-table").innerHTML = table(list, cols, { rowClass: "clickable", cellClass: { suggested_action: "wrap action-cell" },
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
  $("#eval-summary").innerHTML = '<div class="loading-line">Ejecutando replay de conciliaciones…</div>';
  const r = await api("/api/evals");
  $("#eval-summary").innerHTML = [
    ["Pagos en replay", fmtInt(r.n_payments), "links manuales ocultos"],
    ["Precisión top 1", fmtPct(r.precision_at_1, 1), "en este paquete"],
    ["Cobertura", fmtPct(r.coverage, 1), "pagos con propuesta"],
    ["Confianza alta", fmtPct(r.high_share, 1), "de las propuestas"],
  ].map(([label,value,sub]) => `<div class="eval-kpi"><span>${esc(label)}</span><strong>${value}</strong><small>${esc(sub)}</small></div>`).join("");
  const series = [
    { name: "Precisión top 1", color: "var(--series-1)", points: r.tuning_grid.map((x) => [x.window_days, x.precision_at_1 * 100]) },
    { name: "Cobertura", color: "var(--series-3)", dash: true, points: r.tuning_grid.map((x) => [x.window_days, x.coverage * 100]) },
  ];
  lineChart($("#eval-chart"), series, { label: "Precisión y cobertura del sugeridor por ventana de búsqueda", xStep: 7, xLabel: "Ventana en días:", markerX: r.params.window_days, markerLabel: "Configuración usada" });
  $("#eval-holdout").innerHTML = `<div class="holdout-split"><div><strong>${fmtInt(r.holdout.tune_even_ids.n_payments)}</strong><span>pagos de ajuste</span><b>${fmtPct(r.holdout.tune_even_ids.precision_at_1,1)} precisión</b></div><div class="split-mark">→</div><div><strong>${fmtInt(r.holdout.report_odd_ids.n_payments)}</strong><span>pagos fuera de muestra</span><b>${fmtPct(r.holdout.report_odd_ids.precision_at_1,1)} precisión</b></div></div><p>La separación es por ID par/impar, no por tiempo. Es útil como comprobación de implementación, pero no sustituye una evaluación en libros con más competencia entre facturas.</p>`;
  $("#eval-caveats").innerHTML = `<div class="evidence-stat"><strong>${fmtInt(r.companies_with_repeated_amounts)}</strong><span>compañías con facturas abiertas repetidas por importe</span></div><p>En este paquete, los ${fmtInt(r.n_payments)} pagos del replay tenían un solo candidato. Por eso el 100% no demuestra que el ranking resuelva ambigüedades.</p><p>La prueba sí confirma que la referencia para ligar pagos existe y respalda probar el reintento cuando llega el detalle tardío de Proveedor A.</p>`;
  const groups = Object.entries(r.by_kind || {}).map(([name, x]) => ({ segment: name, n_payments: x.n_payments, high_share: x.high_share, precision: x.precision_at_1 }));
  $("#evals").innerHTML = `<div class="notice">El score perfecto es específico de este paquete: úsalo para verificar la lógica del replay, no como promesa de precisión en producción.</div><h3>Detalle por tipo de propuesta</h3><div class="table-wrap">${table(groups, ["segment", "n_payments", "high_share", "precision"], { format: { segment: (v) => esc(({ SINGLE_EXACT: "Importe exacto", MULTI_INVOICE: "Varias facturas", PARTIAL: "Pago parcial" })[v] || v), high_share: (v) => fmtPct(v,1), precision: (v) => fmtPct(v,1) } })}</div><h3>Resultado del conjunto</h3>${kv({ "Tiempo manual potencial en la muestra": `${fmtInt(r.minutes_saved_total)} min`, "Precisión cuando hay propuesta": fmtPct(r.precision_at_1_when_suggested,1), "Recall top 3": fmtPct(r.recall_at_3,1), "Tiempo medio por liga manual": `${Number(r.minutes_per_link).toFixed(1)} min` })}`;
}

/* ---------- tabs, upload ---------- */
const RENDER = { overview: renderOverview, decision: renderSimulator, tripwires: renderTripwires, incident: renderIncident, rehearsal: renderRehearsal, risk: renderRisk, review: renderReview, company: () => {}, atrisk: renderAtRisk, quality: renderQuality, experiment: renderExperiment, evals: renderEvals };
// A view that fails never stays on "loading…": it shows what failed and a retry button.
const SKELETON = '<div class="tab-skeleton" aria-busy="true" aria-label="Cargando"><div class="sk sk-line sk-w30"></div><div class="sk-row"><span class="sk sk-card"></span><span class="sk sk-card"></span><span class="sk sk-card"></span></div><div class="sk sk-block"></div></div>';
function runTab(name) {
  const tab = document.getElementById("tab-" + name);
  const view = tab && tab.querySelector("[id$='-view']");
  if (view && !view.children.length) view.innerHTML = SKELETON;
  return Promise.resolve().then(() => RENDER[name]()).catch((e) => {
    if (view) view.querySelectorAll(".tab-skeleton").forEach((x) => x.remove());
    const tab = document.getElementById("tab-" + name);
    const box = document.createElement("div");
    box.className = "load-error";
    box.innerHTML = `<strong>No se pudo cargar esta vista.</strong><span>${esc(e.message || String(e))}</span><button type="button" class="btn btn-quiet">Reintentar</button>`;
    // A 404 on a route this page knows means the server process predates the page: say so.
    fetch("/api/version").then((r) => r.ok ? r.json() : null).catch(() => null).then((v) => {
      if (!v || v.api < PAGE_API) {
        const span = box.querySelector("span");
        if (span) span.textContent = "Este servidor corre una versión anterior de la app. Detenlo y vuelve a iniciarlo con python3 -m billpay serve.";
      }
    });
    if (tab) {
      tab.querySelectorAll(".loading-line, .load-error").forEach((x) => x.remove());
      const host = tab.querySelector("[id$='-view']") || tab;
      host.prepend(box);
      box.querySelector("button").onclick = () => { box.remove(); runTab(name); };
    }
    notice(e.message, true);
  });
}
function selectTab(name) {
  document.querySelectorAll(".tabs button").forEach((b) => b.setAttribute("aria-selected", b.dataset.tab === name));
  document.querySelectorAll(".tab").forEach((t) => { t.hidden = t.id !== "tab-" + name; });
  // Deep link: /#decision opens that view; the overview keeps a clean URL.
  try { history.replaceState(null, "", name === "overview" ? location.pathname + location.search : "#" + name); } catch (_) {}
}
document.querySelectorAll(".tabs button").forEach((b) => b.addEventListener("click", () => {
  selectTab(b.dataset.tab);
  runTab(b.dataset.tab);
}));
$("#f-search").addEventListener("input", () => { REVIEW_PAGE = 0; drawReview(); });
["#f-state", "#f-offer", "#f-channel", "#f-size", "#f-sort"].forEach((id) => $(id).addEventListener("change", () => { REVIEW_PAGE = 0; drawReview(); }));
$("#review-prev").addEventListener("click", () => { REVIEW_PAGE = Math.max(0, REVIEW_PAGE - 1); drawReview(); });
$("#review-next").addEventListener("click", () => { REVIEW_PAGE += 1; drawReview(); });
$("#story-review").addEventListener("click", () => openReviewState("LAPSED"));
$("#curve-mode").addEventListener("change", () => renderCurve());
$("#company-form").addEventListener("submit", (e) => { e.preventDefault(); const v = $("#company-id").value.trim().toUpperCase(); if (v) renderCompany(v); });
$("#interviewed").innerHTML = Object.entries(INTERVIEWS).map(([c, e]) => `<a href="#" data-c="${c}">${e}</a>`).join(" · ");
$("#interviewed").onclick = (e) => { const a = e.target.closest("a[data-c]"); if (a) { e.preventDefault(); openCompany(a.dataset.c); } };

function setDataset(key, label) {
  DS = key;
  $("#ds-label").textContent = label;
  $("#ds-reset").hidden = key === "default";
  const dl = $("#dl-review");  // the Companies tab download: the five columns for the loaded data
  if (dl) dl.href = "/api/review.csv" + (key === "default" ? "" : "?ds=" + key);
  REVIEW = [];
  selectTab("overview");
  renderOverview().catch((e) => notice(e.message, true));
}
$("#zip").addEventListener("change", async (e) => {
  const f = e.target.files[0]; if (!f) return;
  notice("Cargando y revisando " + f.name + "…");
  try {
    const res = await fetch("/api/upload", { method: "POST", headers: { "Content-Type": "application/zip" }, body: f });
    const body = await res.json();
    if (!res.ok) throw new Error(body.error || res.statusText);
    notice(`Listo: ${f.name}, ${body.companies} compañías. Los datos cargados viven solo en memoria.`);
    setDataset(body.ds, "ZIP: " + f.name);
  } catch (err) { notice("No se pudo cargar el ZIP: " + err.message, true); }
  e.target.value = "";
});
$("#ds-reset").addEventListener("click", () => { notice(""); setDataset("default", "packet"); });

renderOverview().catch((e) => notice(e.message, true));
function openDeepLink() {
  const deep = (location.hash || "").slice(1);
  if (deep && deep !== "overview" && RENDER[deep]) { selectTab(deep); runTab(deep); }
}
openDeepLink();
window.addEventListener("hashchange", openDeepLink);
populateCompanyList().catch(() => {});


/* ===== Preferences: language (ES/EN) and theme (light/dark) ===== */
function currentTab() {
  const b = document.querySelector('.tabs button[aria-selected="true"]');
  return b ? b.dataset.tab : "overview";
}
function applyLanguage() {
  document.documentElement.setAttribute("lang", LANG);
  document.querySelectorAll(".seg button[data-lang]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.lang === LANG)));
  if (typeof window.translateTree === "function") window.translateTree(document.body, LANG);
  document.title = LANG === "en" ? "Clara · Retention radar" : "Clara · Radar de retención";
}
function setLanguage(lang) {
  if (lang === LANG) return;
  LANG = lang;
  try { localStorage.setItem("bp.lang", lang); } catch (_) {}
  const tab = currentTab();
  const done = tab === "company" && CURRENT_CID ? renderCompany(CURRENT_CID) : runTab(tab);
  Promise.resolve(done).catch((e) => notice(e.message, true)).finally(applyLanguage);
  applyLanguage();
}
document.querySelectorAll(".seg button[data-lang]").forEach((b) => b.addEventListener("click", () => setLanguage(b.dataset.lang)));
if (typeof window.observeTranslations === "function") window.observeTranslations(document.body, () => LANG);
applyLanguage();

function setTheme(theme) {
  document.documentElement.setAttribute("data-theme", theme);
  try { localStorage.setItem("bp.theme", theme); } catch (_) {}
  const b = $("#theme-btn");
  if (b) { const label = theme === "dark" ? "Modo claro" : "Modo oscuro"; b.setAttribute("aria-label", label); b.title = label; }
}
$("#theme-btn").addEventListener("click", () => setTheme(document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark"));
setTheme(document.documentElement.getAttribute("data-theme") === "dark" ? "dark" : "light");

/* ===== Portfolio copilot (Claude when configured; deterministic answer otherwise) ===== */
const CHAT = [];          // [{role, content}] sent back as history (max 8 turns)
let CHAT_BUSY = false;
function mdLite(text) {
  // Minimal, escape-first formatting: paragraphs and "- " bullets. No HTML from the model.
  const lines = esc(text).split("\n");
  let html = "", inList = false;
  lines.forEach((l) => {
    const m = l.match(/^\s*[-•*]\s+(.*)$/);
    if (m) { if (!inList) { html += "<ul>"; inList = true; } html += `<li>${m[1].replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")}</li>`; return; }
    if (inList) { html += "</ul>"; inList = false; }
    if (l.trim()) html += `<p>${l.replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")}</p>`;
  });
  return html + (inList ? "</ul>" : "");
}
function chatBubble(role, html, cls) {
  const chat = $("#chat");
  const empty = chat.querySelector(".chat-empty"); if (empty) empty.remove();
  const div = document.createElement("div");
  div.className = `msg ${role}${cls ? " " + cls : ""}`;
  div.setAttribute("data-no-i18n", "");   // the conversation stays as written; the answer already comes in LANG
  div.innerHTML = html;
  chat.appendChild(div);
  chat.scrollTop = chat.scrollHeight;
  return div;
}
async function copilotStatusLine() {
  const st = await api("/api/copilot/status").catch(() => null);
  const p = st && st.portfolio;
  $("#copilot-mode").textContent = p && p.enabled
    ? `IA activa · ${p.model} · contexto: ${CURRENT_CID || "toda la cartera"}`
    : `Sin clave de IA: respuestas deterministas desde los datos · contexto: ${CURRENT_CID || "toda la cartera"}`;
}
function openCopilot() {
  $("#copilot").hidden = false;
  document.body.classList.add("drawer-open");
  copilotStatusLine();
  $("#ask").focus();
}
function closeCopilot() { $("#copilot").hidden = true; document.body.classList.remove("drawer-open"); }
async function askCopilot(question, mode) {
  if (CHAT_BUSY) return;
  mode = mode || "chat";
  if (mode === "explain_company" && !CURRENT_CID) return;
  const shown = mode === "explain_company" ? (LANG === "en" ? `Explain ${CURRENT_CID}` : `Explícame ${CURRENT_CID}`) : question;
  if (!shown) return;
  CHAT_BUSY = true; $("#ask-send").disabled = true;
  chatBubble("user", esc(shown));
  const bot = chatBubble("bot", "", "typing");
  let text = "", source = "", model = "";
  try {
    const qs = [DS === "default" ? "" : `ds=${encodeURIComponent(DS)}`, LANG === "en" ? "lang=en" : ""].filter(Boolean).join("&");
    const res = await fetch("/api/copilot/ask" + (qs ? "?" + qs : ""), {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question: mode === "chat" ? question : "", mode, company_id: CURRENT_CID, lang: LANG, history: CHAT.slice(-8) }),
    });
    if (!res.ok) { const b = await res.json().catch(() => ({})); throw new Error(b.error || res.statusText); }
    const reader = res.body.getReader(); const dec = new TextDecoder(); let buf = "";
    for (;;) {
      const { value, done } = await reader.read(); if (done) break;
      buf += dec.decode(value, { stream: true });
      let nl;
      while ((nl = buf.indexOf("\n")) >= 0) {
        const lineText = buf.slice(0, nl); buf = buf.slice(nl + 1);
        if (!lineText.trim()) continue;
        const ev = JSON.parse(lineText);
        if (ev.t) { text += ev.t; bot.innerHTML = mdLite(text); $("#chat").scrollTop = $("#chat").scrollHeight; }
        if (ev.error) throw new Error(ev.error);
        if (ev.done) { source = ev.source; model = ev.model || ""; }
      }
    }
    bot.classList.remove("typing");
    bot.insertAdjacentHTML("beforeend", `<span class="src">${source === "ai" ? (LANG === "en" ? `AI-generated (${esc(model)}) from the app's data · check numbers in their view` : `Generado por IA (${esc(model)}) con los datos de la app · verifica los números en su vista`) : (LANG === "en" ? "Deterministic answer (no AI) · from the data" : "Respuesta determinista (sin IA) · desde los datos")}</span>`);
    CHAT.push({ role: "user", content: mode === "chat" ? question : `Explica ${CURRENT_CID}` }, { role: "assistant", content: text });
    while (CHAT.length > 8) CHAT.splice(0, 2);
  } catch (e) {
    bot.classList.remove("typing"); bot.classList.add("err");
    bot.textContent = (LANG === "en" ? "Could not answer: " : "No pude responder: ") + e.message;
  } finally { CHAT_BUSY = false; $("#ask-send").disabled = false; }
}
$("#copilot-btn").addEventListener("click", () => ($("#copilot").hidden ? openCopilot() : closeCopilot()));
$("#copilot-close").addEventListener("click", closeCopilot);
document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !$("#copilot").hidden) closeCopilot(); });
$("#chips").addEventListener("click", (e) => {
  const c = e.target.closest(".chip"); if (!c) return;
  if (c.dataset.mode === "explain_company") askCopilot("", "explain_company"); else askCopilot(c.dataset.q, "chat");
});
$("#composer").addEventListener("submit", (e) => { e.preventDefault(); const q = $("#ask").value.trim(); if (!q) return; $("#ask").value = ""; askCopilot(q, "chat"); });
$("#ask").addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); $("#composer").requestSubmit(); } });


/* ===== Risk score in the company file ===== */
const L = (o) => (o && typeof o === "object" ? (o[LANG] || o.es || "") : (o || ""));
const LEVEL_NAMES = { HIGH: "Alto", MEDIUM: "Medio", LOW: "Bajo" };
async function renderCompanyRisk(cid) {
  const el = $("#company-risk"); if (!el) return;
  try {
    const r = await api("/api/risk/" + encodeURIComponent(cid));
    el.innerHTML = `<p class="eyebrow">ALERTA TEMPRANA</p><h2>Riesgo de dejar BillPay</h2>
      <div class="risk-score"><strong>${fmtPct(r.probability, 0)}</strong><span class="badge ${r.level === "HIGH" ? "LOW" : r.level === "MEDIUM" ? "MEDIUM" : "HIGH"}">${esc(LEVEL_NAMES[r.level] || r.level)}</span></div>
      <p class="muted small">Calculado con sus primeros 30 días y su perfil al darse de alta.</p>
      ${r.drivers.length ? `<h3>Lo que más sube su riesgo</h3><ul class="driver-list">${r.drivers.map((d) => `<li><span>${esc(L(d.label))}</span><i class="push-bar" data-w="${Math.min(100, d.push * 25)}"></i></li>`).join("")}</ul>` : '<p class="muted small">Ningún factor lo empuja por encima del promedio.</p>'}
      <p class="risk-foot">Asociación, no causa. No cambia el estado de la regla.</p>`;
    el.querySelectorAll(".push-bar").forEach((b) => { b.style.width = b.dataset.w + "%"; });
  } catch (e) {
    el.innerHTML = `<p class="eyebrow">ALERTA TEMPRANA</p><p class="muted small">Sin puntaje: tiene menos de 30 días de historia.</p>`;
  }
}

/* ===== Risk and alerts view ===== */
const KIND_ALERT = { EARLY_RISK: "Riesgo temprano", FRICTION_RISING: "Fricción en aumento" };
let ALERT_FILTER = "ALL";
async function renderRisk() {
  const view = $("#risk-view");
  view.innerHTML = '<div class="loading-line">Entrenando y validando el modelo…</div>';
  const [risk, al] = await Promise.all([api("/api/risk"), api("/api/alerts")]);
  const m = risk.model;
  const kpis = `<div class="risk-kpis">
    <div><span>AUC CON COMPAÑÍAS NO VISTAS</span><strong>${m.auc_test.toFixed(2)}</strong><small>vs ${m.auc_segment_baseline.toFixed(2)} usando solo el segmento</small></div>
    <div><span>ERROR DE PROBABILIDAD (BRIER)</span><strong>${m.brier_test.toFixed(3)}</strong><small>vs ${m.brier_base_rate.toFixed(3)} si se predice la tasa promedio</small></div>
    <div><span>COMPAÑÍAS DE PRUEBA</span><strong>${fmtInt(m.n_test)}</strong><small>entrenado con ${fmtInt(m.n_train)}; separación fija por id</small></div>
    <div><span>ALERTAS ANTES DEL CIERRE</span><strong>${fmtInt(al.alerts.length)}</strong><small>${fmtMXN(al.stake_mxn_month_total)} al mes en juego</small></div></div>`;
  // calibration: predicted vs observed on the held-out set, one axis (both are rates)
  const calib = `<article class="panel"><p class="eyebrow">CALIBRACIÓN</p><h2>Cuando dice 80%, ¿pasa 80%?</h2><p class="muted small">Cada punto es un grupo de compañías de prueba; su tamaño, cuántas son. Sobre la diagonal, la probabilidad coincide con lo que pasó.</p><div class="echart-box h300" id="calib-chart"></div></article>`;
  const maxW = Math.max(...m.coefficients.map((c) => Math.abs(c.weight)));
  const weights = `<article class="panel"><p class="eyebrow">QUÉ MIRA EL MODELO</p><h2>Pesos, de mayor a menor</h2><p class="muted small">Hacia la derecha sube el riesgo, hacia la izquierda lo baja. Flujo de pago comparado contra archivo masivo.</p><div class="weights">${m.coefficients.slice(0, 10).map((c) => `<div class="weight-row"><span>${esc(L(c.label))}</span><div class="weight-track"><i class="${c.weight > 0 ? "up" : "down"}" data-w="${(Math.abs(c.weight) / maxW) * 50}"></i></div><b>${c.weight > 0 ? "+" : "−"}${Math.abs(c.weight).toFixed(2)}</b></div>`).join("")}</div></article>`;
  const filters = ["ALL", "EARLY_RISK", "FRICTION_RISING"].map((k) => `<button type="button" class="chip${ALERT_FILTER === k ? " on" : ""}" data-k="${k}">${k === "ALL" ? "Todas" : KIND_ALERT[k]} <b>${k === "ALL" ? al.alerts.length : al.counts[k]}</b></button>`).join("");
  const alertHead = `<article class="panel alerts-panel"><div class="panel-head"><div><p class="eyebrow">ESTA SEMANA</p><h2>Alertas antes del cierre del ${esc(al.close)}</h2><p class="muted small">Hacer antes del ${esc(al.due)}. Orden: dinero en juego al mes (probabilidad × contribución).</p></div><div class="alert-actions"><button class="btn btn-quiet" id="alerts-copy">Copiar resumen para CS</button><button class="btn btn-dark" id="alerts-csv">Descargar CSV</button></div></div><div class="chips alert-filters">${filters}</div><div class="table-wrap" id="alerts-table"></div><details class="digest"><summary>Ver el resumen de texto</summary><pre id="alerts-digest"></pre></details></article>`;
  view.innerHTML = kpis + `<div class="risk-grid">${calib}${weights}</div>` + alertHead + `<p class="risk-foot">${esc(LANG === "en" ? m.caveat : "Asociación, no causa. Solo usa los primeros 30 días y el perfil de alta; nunca cambia las cinco columnas del review.")}</p>`;
  view.querySelectorAll(".weight-track i").forEach((i) => { i.style.width = i.dataset.w + "%"; });
  Charts.calibration($("#calib-chart"), m.calibration_test, { x: "Probabilidad predicha", y: "Se fueron de verdad", group: "Grupo de compañías de prueba", n: "Compañías" });
  $("#alerts-digest").textContent = al.digest;
  const draw = () => {
    const rows = al.alerts.filter((a) => ALERT_FILTER === "ALL" || a.kind === ALERT_FILTER);
    $("#alerts-table").innerHTML = table(rows, ["rank", "company_id", "kind", "probability", "stake_mxn_month", "why", "action"], {
      rowClass: "clickable", num: ["rank", "probability", "stake_mxn_month"], cellClass: { why: "wrap", action: "wrap action-cell" },
      format: { kind: (v) => `<span class="badge ${v === "EARLY_RISK" ? "MEDIUM" : "LOW"}">${esc(KIND_ALERT[v])}</span>`, probability: (v) => fmtPct(v, 0), stake_mxn_month: (v) => fmtInt(v), why: (v) => esc(L(v)), action: (v) => esc(L(v)) } });
    $("#alerts-table").onclick = (e) => { const tr = e.target.closest("tr[data-i]"); if (tr) openCompany(rows[+tr.dataset.i].company_id); };
  };
  draw();
  view.querySelector(".alert-filters").onclick = (e) => { const b = e.target.closest("[data-k]"); if (!b) return; ALERT_FILTER = b.dataset.k; view.querySelectorAll(".alert-filters .chip").forEach((c) => c.classList.toggle("on", c.dataset.k === ALERT_FILTER)); draw(); };
  $("#alerts-copy").onclick = async () => { try { await navigator.clipboard.writeText(al.digest); notice("Resumen copiado. Pégalo donde trabaja CS."); } catch (_) { notice("No se pudo copiar; usa «Ver el resumen de texto».", true); } };
  $("#alerts-csv").onclick = () => {
    const cols = ["rank", "company_id", "kind", "probability", "stake_mxn_month", "due", "why", "action"];
    download("alertas_cierre.csv", [cols.join(",")].concat(al.alerts.map((a) => cols.map((c) => csvCell(c === "why" || c === "action" ? L(a[c]) : a[c])).join(","))).join("\n"));
  };
}

/* ===== Decision simulator ===== */
const SIM_UI = {
  a_lapse_cut: { min: 0, max: 0.3, step: 0.005, fmt: (v) => (v * 100).toFixed(1) + " pp" },
  a_ship_month: { min: 1, max: 9, step: 1, fmt: (v) => "mes " + v },
  a_capture: { min: 0, max: 1, step: 0.05, fmt: (v) => fmtPct(v, 0) },
  a_eng_weeks: { min: 8, max: 48, step: 1, fmt: (v) => v + " sem." },
  f_conversion: { min: 0, max: 0.5, step: 0.05, fmt: (v) => fmtPct(v, 0) },
  c_run_rate: { min: 0, max: 20e6, step: 500000, fmt: (v) => fmtMXN(v) },
  c_fee: { min: 0, max: 0.01, step: 0.0005, fmt: (v) => fmtPct(v, 2) },
  c_cannibal: { min: 0, max: 1, step: 0.05, fmt: (v) => fmtPct(v, 0) },
  c_eng_weeks: { min: 8, max: 40, step: 1, fmt: (v) => v + " sem." },
};
let SIM_TIMER = null;
async function renderSimulator() {
  const view = $("#sim-view");
  const base = await api("/api/simulate");
  const groups = [["A + F · RETENCIÓN", ["a_lapse_cut", "a_ship_month", "a_capture", "a_eng_weeks", "f_conversion"]], ["C · PILOTO DE COBRANZA", ["c_run_rate", "c_fee", "c_cannibal", "c_eng_weeks"]]];
  const slider = (k) => { const u = SIM_UI[k], v = base.levers[k], d = base.defaults[k]; return `<label class="lever"><span>${esc(L(base.labels[k]))}</span><input type="range" data-k="${k}" min="${u.min}" max="${u.max}" step="${u.step}" value="${v}"><output data-o="${k}">${esc(u.fmt(v))}</output><small>memo: ${esc(u.fmt(d))}</small></label>`; };
  view.innerHTML = `<div class="sim-layout"><aside class="panel sim-levers">${groups.map(([t, ks]) => `<p class="eyebrow">${t}</p>${ks.map(slider).join("")}`).join("")}<button class="btn btn-quiet" id="sim-reset">Volver a los supuestos del memo</button></aside><div id="sim-out"></div></div>`;
  const draw = (r) => {
    const af = r.options["A+F"], c = r.options.C;
    const vals = [af.net_12m, af.net_24m, c.net_12m, c.net_24m];
    const span = Math.max(1, ...vals.map(Math.abs));
    const bar = (v) => `<div class="sim-bar"><i class="${v >= 0 ? "pos" : "neg"}" data-w="${Math.abs(v) / span * 50}"></i></div>`;
    const card = (name, o, title) => `<article class="panel sim-card ${r.better_24m === name ? "winner" : ""}"><p class="eyebrow">${title}</p><div class="sim-rows"><div><span>12 meses</span>${bar(o.net_12m)}<b>${fmtSignedMXN(o.net_12m)}</b></div><div><span>24 meses</span>${bar(o.net_24m)}<b>${fmtSignedMXN(o.net_24m)}</b></div></div><p class="sim-meta">${o.payback_month ? `Se paga en el mes ${o.payback_month} (desde jul 2026)` : "No se paga en 36 meses"} · costo ${fmtMXN(o.cost)} · ${o.eng_weeks} semanas de ingeniería</p><ul class="sim-parts">${Object.entries(o.parts).map(([k, v]) => `<li><span>${esc(SIM_PARTS[k] || k)}</span><b>${fmtSignedMXN(v)}</b></li>`).join("")}</ul></article>`;
    const w12 = r.options[r.better_12m].net_12m, w24 = r.options[r.better_24m].net_24m;
    const verdict = r.better_12m === r.better_24m
      ? (w24 >= 0 ? `${r.better_24m} gana en los dos horizontes.` : `${r.better_24m} pierde menos en los dos horizontes; ninguna se paga a 24 meses.`)
      : (w12 >= 0 ? `${r.better_12m} gana en 12 meses` : `${r.better_12m} pierde menos en 12 meses`) + "; " + (w24 >= 0 ? `${r.better_24m} gana a 24 meses.` : `${r.better_24m} pierde menos a 24 meses.`);
    $("#sim-out").innerHTML = `<div class="sim-verdict"><p class="eyebrow">LECTURA</p><h2>${esc(verdict)}</h2><p class="muted small">${r.capacity.both_fit ? "Las dos caben en las 72 semanas" : "Las dos juntas no caben en las 72 semanas"} (A + F ${r.capacity.eng_weeks_A_F}, ambas ${r.capacity.eng_weeks_both}).</p></div><article class="panel sim-trajectory"><p class="eyebrow">RESULTADO ACUMULADO</p><h2>Cuándo se paga cada opción</h2><p class="muted small">Desde el mes 12, cada opción avanza a su ritmo del mes 12. El primer año es un total, no mes a mes.</p><div class="echart-box h260" id="sim-chart"></div></article>${card("A+F", af, "A + F · LIGAR CADA PAGO Y MEDIR")}${card("C", c, "C · PILOTO DE COBRANZA")}<p class="risk-foot">Mismo modelo que el memo. Con los supuestos del memo da A + F −882,166 / +322,854 y C −872,401 / −1,284,002 (un test lo verifica).</p>`;
    $("#sim-out").querySelectorAll(".sim-bar i").forEach((i) => { i.style.width = i.dataset.w + "%"; });
    Charts.trajectory($("#sim-chart"), [{ name: "A + F", points: af.trajectory, payback: af.payback_month, colorIndex: 0 }, { name: "C · cobranza", points: c.trajectory, payback: c.payback_month, colorIndex: 1 }], { x: "Mes desde julio 2026", month: "Mes", payback: "se paga · mes {m}" });
  };
  draw(base);
  const update = () => {
    const qs = [...view.querySelectorAll("input[type=range]")].map((i) => `${i.dataset.k}=${encodeURIComponent(i.value)}`).join("&");
    clearTimeout(SIM_TIMER);
    SIM_TIMER = setTimeout(async () => { try { draw(await api("/api/simulate?" + qs)); } catch (e) { notice(e.message, true); } }, 120);
  };
  view.querySelectorAll("input[type=range]").forEach((i) => i.addEventListener("input", () => { view.querySelector(`[data-o="${i.dataset.k}"]`).textContent = SIM_UI[i.dataset.k].fmt(Number(i.value)); update(); }));
  $("#sim-reset").onclick = () => { view.querySelectorAll("input[type=range]").forEach((i) => { i.value = base.defaults[i.dataset.k]; view.querySelector(`[data-o="${i.dataset.k}"]`).textContent = SIM_UI[i.dataset.k].fmt(base.defaults[i.dataset.k]); }); draw(base); };
}
const SIM_PARTS = { new_mid_kept: "Medianas nuevas que se quedan", at_risk_kept: "Cuentas en riesgo retenidas", experiment: "Efecto del experimento F", collection_fees: "Comisiones de cobranza", spei_fees: "Comisiones SPEI nuevas", credit_margin_lost: "Margen de crédito que se pierde" };

/* ===== Bet traffic light (tripwires) ===== */
const TW_STATUS = { ok: "Se sostiene", watch: "Vigilar", tripped: "Cambiar de rumbo", baseline: "Línea base", pending: "Pendiente" };
function twValue(sg) {
  if (sg.value == null) return "–";
  if (sg.unit === "share") return fmtPct(sg.value, 1);
  if (sg.unit === "minutes") return `${fmtInt(Math.round(sg.value / 60))} h`;
  if (sg.unit === "per_month") return `${Number(sg.value).toFixed(1)} al mes`;
  if (sg.unit === "date") return esc(sg.value);
  return fmtInt(sg.value);
}
async function renderTripwires() {
  const view = $("#tripwires-view");
  view.innerHTML = '<div class="loading-line">Midiendo las condiciones del memo…</div>';
  const r = await api("/api/tripwires");
  const order = ["tripped", "watch", "ok", "pending", "baseline"];
  const summary = order.filter((k) => r.counts[k]).map((k) => `<div class="tw-count ${k}"><i></i><strong>${r.counts[k]}</strong><span>${TW_STATUS[k]}</span></div>`).join("");
  view.innerHTML = `<div class="tw-summary">${summary}</div><div class="tw-grid">${r.signals.map((sg, i) => `
    <article class="panel tw-card ${sg.status}">
      <div class="tw-head"><span class="tw-badge ${sg.status}">${TW_STATUS[sg.status]}</span>${sg.threshold != null && sg.unit === "share" ? `<small>umbral ${fmtPct(sg.threshold, 1)}</small>` : sg.threshold != null && sg.unit === "per_month" ? `<small>umbral ${sg.threshold} al mes</small>` : ""}</div>
      <h3>${esc(L({ es: sg.es, en: sg.en }))}</h3>
      <div class="tw-value">${twValue(sg)}</div>
      ${sg.series.length ? `<div class="echart-box h110" id="tw-spark-${i}"></div>` : `<div class="tw-date">Primera lectura: <b>${esc(sg.value)}</b></div>`}
      <p class="tw-note">${esc(L({ es: sg.note_es, en: sg.note_en }))}</p>
      <p class="tw-trigger"><b>Si se cruza:</b> ${esc(L({ es: sg.triggers_es, en: sg.triggers_en }))}</p>
    </article>`).join("")}</div>
    <p class="risk-foot">Meses completos, enero a junio de 2026. “Línea base” es el problema medido antes de A: es lo que la apuesta tiene que mover.</p>`;
  r.signals.forEach((sg, i) => {
    if (!sg.series.length) return;
    const fmt = sg.unit === "share" ? (v) => fmtPct(v, 1) : sg.unit === "minutes" ? (v) => `${fmtInt(v)} min` : (v) => fmtInt(v);
    const color = { tripped: "var(--rust)", watch: "var(--series-3)", ok: "var(--series-1)", baseline: "var(--series-5)" }[sg.status];
    Charts.spark($(`#tw-spark-${i}`), sg.series, { fmt, threshold: sg.unit === "share" ? sg.threshold : sg.unit === "per_month" ? sg.threshold : null, color });
  });
}

/* ===== Payment incident desk ===== */
const LINK_NAMES = { AUTO_CREATE: "Ligado al crearse", AUTO_MATCHER: "Ligado por el conciliador", MANUAL: "Ligado a mano", NEVER: "Nunca se ligó", REJECTED: "Rechazado" };
async function renderIncident() {
  const ex = await api("/api/incident/examples").catch(() => ({ examples: [] }));
  $("#incident-examples").innerHTML = ex.examples.map((q) => `<button type="button" class="chip" data-q="${esc(q)}">${esc(q)}</button>`).join("");
  $("#incident-examples").onclick = (e) => { const b = e.target.closest("[data-q]"); if (b) { $("#incident-q").value = b.dataset.q; runIncident(b.dataset.q); } };
  $("#incident-form").onsubmit = (e) => { e.preventDefault(); runIncident($("#incident-q").value); };
  if (!$("#incident-view").innerHTML && ex.examples.length) { $("#incident-q").value = ex.examples[0]; runIncident(ex.examples[0]); }
}
async function runIncident(q) {
  const view = $("#incident-view");
  if (!q || !q.trim()) return;
  view.innerHTML = '<div class="loading-line">Buscando en los ocho archivos…</div>';
  const r = await api("/api/incident?q=" + encodeURIComponent(q.trim()));
  if (!r.ok) { view.innerHTML = `<div class="notice">${esc(r.error)}</div>`; return; }
  const b = r.blast;
  const kpis = [
    ["Pagos", fmtInt(b.payments), `${fmtInt(b.companies)} ${b.companies === 1 ? "compañía" : "compañías"}`],
    ["Monto", fmtMXN(b.amount_mxn), `${fmtMXN(b.amount_at_risk_mxn)} rechazado o sin ligar`],
    ["Rechazados", fmtInt(b.rejected), "el dinero no salió o regresó"],
    ["Sin ligar", fmtInt(b.never_linked), `${fmtInt(b.linked_by_hand)} ligados a mano`],
  ];
  const parts = [
    { label: "Ligados solos", value: b.linked_automatically, color: "var(--series-1)" },
    { label: "Ligados a mano", value: b.linked_by_hand, color: "var(--series-3)" },
    { label: "Nunca se ligaron", value: b.never_linked, color: "var(--series-2)" },
    { label: "Rechazados", value: b.rejected, color: "var(--series-5)" },
  ].filter((p) => p.value);
  view.innerHTML = `<div class="incident-head"><p class="eyebrow">${esc(r.kind.replace("_", " ").toUpperCase())}</p><h2>${esc(r.title)}</h2></div>
    <section class="company-kpis">${kpis.map(([l, v, sub]) => `<div><span>${l}</span><strong>${v}</strong><small>${esc(sub)}</small></div>`).join("")}</section>
    <article class="panel"><p class="eyebrow">QUÉ PASÓ CON CADA PAGO</p><div class="echart-box h40" id="incident-split"></div><div class="legend incident-legend">${parts.map((p) => `<span>${svgBox(p.color)}${esc(p.label)} <b>${fmtInt(p.value)}</b></span>`).join("")}</div></article>
    <div class="incident-grid"><article class="panel"><p class="eyebrow">QUÉ HACER, EN ORDEN</p><ol class="incident-steps">${r.checklist.map((x) => `<li>${esc(x)}</li>`).join("")}</ol></article>
    <article class="panel"><p class="eyebrow">LÍNEA DE TIEMPO</p>${r.timeline.length ? `<ul class="timeline">${r.timeline.map((t) => `<li><time>${esc(t.at || "—")}</time><span>${esc(t.what)}</span></li>`).join("")}</ul>` : '<p class="muted small">Sin eventos puntuales: mira la lista de pagos.</p>'}
    <p class="eyebrow tw-sub">A QUIÉN AVISAR PRIMERO</p><div class="table-wrap">${table(b.top_companies, ["company_id", "payments", "state"], { rowClass: "clickable", num: ["payments"], format: { state: (v) => stateCell(v) } })}</div></article></div>
    <details class="eval-details"><summary>Ver los ${fmtInt(r.payments.length)} pagos${r.truncated ? ` (y ${fmtInt(r.truncated)} más)` : ""}</summary><div class="table-wrap">${table(r.payments, ["payment_id", "company_id", "created_at", "origin", "provider", "amount_mxn", "status", "link"], { num: ["amount_mxn"], format: { amount_mxn: (v) => fmtInt(v), link: (v) => esc(LINK_NAMES[v] || v) } })}</div></details>`;
  view.querySelectorAll(".incident-grid tr[data-i]").forEach((tr) => tr.addEventListener("click", () => openCompany(b.top_companies[+tr.dataset.i].company_id)));
  if (parts.length) Charts.split($("#incident-split"), parts, { height: 26 });
}

/* ===== Session rehearsal: live config change + unseen packet ===== */
async function renderRehearsal() {
  const { cuts } = await api("/api/whatif/cuts");
  const form = $("#whatif-form");
  form.innerHTML = `<label>Corte<select id="whatif-cut">${cuts.map((c) => `<option value="${esc(c.cut)}" data-default="${esc(c.default)}">${esc(c.label)}</option>`).join("")}</select></label><label>Valor nuevo<input id="whatif-value" maxlength="80" autocomplete="off"></label><button class="btn btn-dark" type="submit">Comparar</button><p class="muted small" id="whatif-default"></p>`;
  const sel = $("#whatif-cut"), val = $("#whatif-value");
  const presets = { active_from: "2026-06-01", active_min_payments: "1", immature_from: "2025-12-01", not_due_min_months: "3", contribution_months: "2026-05,2026-06", coverage_from: "2026-05-01", coverage_to: "2026-06-15", active_to: "2026-06-30 23:59:59" };
  const sync = () => { const o = sel.selectedOptions[0]; $("#whatif-default").textContent = `Valor actual: ${o.dataset.default}`; val.value = presets[sel.value] || o.dataset.default; };
  sel.value = "active_from"; sel.onchange = sync; sync();
  form.onsubmit = async (e) => {
    e.preventDefault();
    const out = $("#whatif-out");
    out.innerHTML = '<div class="loading-line">Corriendo el review dos veces…</div>';
    try {
      const r = await api(`/api/whatif?${encodeURIComponent(sel.value)}=${encodeURIComponent(val.value)}`);
      const states = STATES.map((st) => ({ st, a: r.states_before[st] || 0, b: r.states_after[st] || 0 }));
      out.innerHTML = `<div class="whatif-headline"><strong>${fmtInt(r.n_moved)}</strong><span>${r.n_moved === 1 ? "compañía cambia" : "compañías cambian"} de estado</span></div>
        <table class="data whatif-states"><thead><tr><th>Estado</th><th class="num">Valor actual</th><th class="num">Con el cambio</th><th class="num">Diferencia</th></tr></thead><tbody>${states.map((x) => `<tr><td>${stateCell(x.st)}</td><td class="num">${fmtInt(x.a)}</td><td class="num">${fmtInt(x.b)}</td><td class="num ${x.b - x.a ? "delta" : "muted"}">${x.b - x.a > 0 ? "+" : ""}${x.b - x.a}</td></tr>`).join("")}</tbody></table>
        ${Object.keys(r.column_changes).length ? `<p class="small">${Object.entries(r.column_changes).map(([k, n]) => `${esc(FIELD_LABELS[k] || k)}: cambia en ${fmtInt(n)} compañías`).join(" · ")}</p>` : ""}
        ${r.moved.length ? `<details open><summary>Quiénes y por qué (${fmtInt(Math.min(12, r.n_moved))} de ${fmtInt(r.n_moved)})</summary><div class="table-wrap">${table(r.moved.slice(0, 12), ["company_id", "from", "to", "why_after"], { rowClass: "clickable", cellClass: { why_after: "wrap" }, format: { from: (v) => stateCell(v), to: (v) => stateCell(v) } })}</div></details>` : '<p class="muted small">Con la data del caso, este corte no mueve a ninguna compañía.</p>'}
        <p class="eyebrow tw-sub">EL CAMBIO, EN UNA LÍNEA</p><pre class="code-line">${r.edit.map(esc).join("\n")}</pre>
        <p class="eyebrow tw-sub">TESTS QUE LO CUBREN</p>${r.tests.length ? `<ul class="test-list">${r.tests.map((t) => `<li><code>${esc(t)}</code></li>`).join("")}</ul><pre class="code-line">python3 -m unittest tests.test_config_change -v</pre>` : '<p class="muted small">Ningún test nombra este corte: escribir uno antes del cambio.</p>'}`;
      out.querySelectorAll("tr[data-i]").forEach((tr) => tr.addEventListener("click", () => openCompany(r.moved[+tr.dataset.i].company_id)));
    } catch (err) { out.innerHTML = `<div class="notice error">${esc(err.message)}</div>`; }
  };
  $("#synth-run").onclick = async () => {
    const out = $("#synth-out");
    const seed = Math.max(0, Math.min(9999, parseInt($("#synth-seed").value || "7", 10) || 0));
    out.innerHTML = '<div class="loading-line">Generando el paquete y corriendo el review…</div>';
    try {
      const r = await api("/api/synth?seed=" + seed);
      const ok = r.check.identical;
      out.innerHTML = `<div class="synth-verdict ${ok ? "ok" : "bad"}"><strong>${ok ? "Idénticas" : "Diferencias"}</strong><span>${ok ? `Las cinco columnas coinciden en las ${fmtInt(r.check.companies_checked)} compañías del paquete nuevo.` : `${fmtInt(r.check.n_differences)} diferencias: revisar antes de entregar.`}</span></div>
        ${kv({ "Compañías": `${fmtInt(r.companies)} de ${fmtInt(r.of)}`, "Pagos": fmtInt(r.rows.payments), "Ejemplo de id nuevo": r.sample_ids.length ? `${esc(r.sample_ids[0][0])} → ${esc(r.sample_ids[0][1])}` : "–" })}
        <div class="echart-box h40" id="synth-split"></div><div class="legend">${STATES.filter((st) => r.check.states[st]).map((st) => `<span>${svgBox(STATE_COLOR[st])}${esc(STATE_NAMES[st])} <b>${fmtInt(r.check.states[st])}</b></span>`).join("")}</div>
        <button class="btn btn-quiet" id="synth-open" type="button">Explorar este paquete en la app</button>`;
      Charts.split($("#synth-split"), STATES.filter((st) => r.check.states[st]).map((st) => ({ label: STATE_NAMES[st], value: r.check.states[st], color: STATE_COLOR[st] })), { height: 22 });
      $("#synth-open").onclick = () => setDataset(r.ds, `Paquete sintético · semilla ${r.seed}`);
    } catch (err) { out.innerHTML = `<div class="notice error">${esc(err.message)}</div>`; }
  };
}

/* Sign out: only shown when the server requires sign-in and this browser has a session. */
fetch("/api/session").then((r) => r.ok ? r.json() : null).catch(() => null).then((s) => {
  const b = document.getElementById("logout");
  if (!b || !s || !s.auth || !s.session) return;
  b.hidden = false;
  b.addEventListener("click", () => {
    fetch("/auth/logout", { method: "POST", credentials: "same-origin" }).finally(() => window.location.reload());
  });
});
