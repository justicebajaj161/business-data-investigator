/* Business Data Investigator: single-page UI (vanilla JS, no build step).
 * Security: every value that comes from data, the model or the API is inserted with textContent/createTextNode.
 * innerHTML is never used with dynamic content.
 * Money arrives as integer cents and is formatted with integer arithmetic only.
 */
"use strict";

const SVG_NS = "http://www.w3.org/2000/svg";
const state = { config: null, current: null };

/* ---------------------------------------------------------------- helpers */
function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v === null || v === undefined || v === false) continue;
    if (k === "class") node.className = v;
    else if (k === "text") node.textContent = v;
    else if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
    else node.setAttribute(k, v === true ? "" : v);
  }
  for (const c of children.flat()) {
    if (c === null || c === undefined || c === false) continue;
    node.append(c instanceof Node ? c : document.createTextNode(String(c)));
  }
  return node;
}
function svg(tag, attrs = {}, text) {
  const node = document.createElementNS(SVG_NS, tag);
  for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
  if (text !== undefined) node.textContent = text;
  return node;
}
const int = (n) => Math.abs(n).toLocaleString("en-US");
const sign = (n, signed) => (n < 0 ? "−" : signed && n > 0 ? "+" : "");
function dollars(c, signed = false) {
  const a = Math.abs(c);
  return `${sign(c, signed)}$${Math.floor(a / 100).toLocaleString("en-US")}.${String(a % 100).padStart(2, "0")}`;
}
const cents = (c, signed = false) => `${sign(c, signed)}${int(c)} cents`;
const centsFull = (c, signed = false) => `${cents(c, signed)} (${dollars(c, signed)})`;
const STATUS = {
  complete: { icon: "✓", title: "Complete", badge: "status-ok" },
  complete_with_warnings: { icon: "!", title: "Complete, with warnings: review before relying on it", badge: "status-warn" },
  incomplete: { icon: "■", title: "Incomplete: partial results only", badge: "status-bad" },
  failed: { icon: "✕", title: "Failed: partial results only", badge: "status-bad" },
};
const LABEL_TEXT = { real: "real API call", replayed: "replayed real response", simulated: "SIMULATED" };

async function api(path, options = {}) {
  const res = await fetch(path, { headers: { "Content-Type": "application/json" }, ...options });
  if (!res.ok) {
    let detail = `${res.status} ${res.statusText}`;
    try { const body = await res.json(); detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail); } catch (_) { /* keep */ }
    throw new Error(detail);
  }
  return res.json();
}

/* ---------------------------------------------------------------- header, history, ask form */
function renderRuntime(cfg) {
  const box = document.getElementById("runtime");
  box.replaceChildren(...[
    el("span", { class: `badge ${cfg.llm_mode === "live" ? "live" : "replayed"}`,
                 title: cfg.llm_mode === "live" ? `Real API calls; every response is recorded to ${cfg.replay_dir}/`
                                                 : "No API calls: replays saved real responses (replays/)" },
       cfg.llm_mode === "live" ? "LIVE mode" : "REPLAY mode"),
    cfg.llm_mode === "live" && !cfg.api_key_set ? el("span", { class: "badge status-bad" }, "API key missing") : null,
    el("span", {}, `model ${cfg.model}`),
    el("span", {}, "·"),
    el("span", {}, `DB ${cfg.db_file}`),
    el("span", {}, "·"),
    el("span", {}, `prompt ${cfg.prompt_version}`),
  ].filter(Boolean));
  const examples = document.getElementById("examples");
  const recorded = cfg.recorded_cases.filter((c) => c.same_db && !c.parent_case);
  const recordedQs = new Set(recorded.map((c) => c.question));
  examples.replaceChildren(
    ...recorded.map((c) => chip(c.question, cfg.llm_mode === "live" ? "recorded case; live mode makes a new real call"
                                                                     : "recorded: replayable without a key")),
    ...cfg.examples.filter((q) => !recordedQs.has(q)).map((q) => chip(q, cfg.llm_mode === "live" ? "" : "needs live mode")),
  );
  const sel = document.getElementById("simulate");
  for (const [name, desc] of Object.entries(cfg.simulations)) {
    sel.append(el("option", { value: name }, `SIMULATED: ${name.replace("_", " ")}: ${desc}`));
  }
}
function chip(question, tag) {
  return el("button", { type: "button", class: "chip", onclick: () => { document.getElementById("question").value = question; } },
    question, tag ? el("span", { class: "tag" }, `(${tag})`) : null);
}

async function refreshHistory() {
  const list = document.getElementById("history");
  let items = [];
  try { items = await api("/api/investigations"); } catch (e) { list.replaceChildren(el("li", { class: "empty" }, `Could not load history: ${e.message}`)); return; }
  if (!items.length) { list.replaceChildren(el("li", { class: "empty" }, "No investigations yet.")); return; }
  list.replaceChildren(...items.map((it) => {
    const st = STATUS[it.status] || { badge: "", title: it.status };
    return el("li", {},
      el("button", { type: "button", class: it.parent_id ? "indent" : "", "aria-current": state.current && state.current.id === it.id ? "true" : "false",
                     onclick: () => loadInvestigation(it.id) },
        el("span", { class: "q" }, it.parent_id ? `↳ ${it.question}` : it.question),
        el("span", { class: "meta" },
          el("span", { class: `badge ${st.badge}` }, it.status.replaceAll("_", " ")),
          ...it.labels.map((l) => el("span", { class: `badge ${l}` }, l)),
          it.saved_in === "reports" ? el("span", { class: "badge" }, "saved report") : null,
          it.db_file && state.config && it.db_file !== state.config.db_file
            ? el("span", { class: "badge", title: `ran on ${it.db_file}` }, it.db_file === "tasks/data/seed.sqlite" ? "original seed DB" : it.db_file)
            : null,
          el("span", {}, it.created_at.replace("T", " ").slice(0, 16)))));
  }));
}

async function loadInvestigation(id) {
  hideError();
  try {
    const inv = await api(`/api/investigations/${encodeURIComponent(id)}`);
    renderInvestigation(inv);
    history.replaceState(null, "", `#${id}`);
    refreshHistory();
  } catch (e) { showError(`Could not load investigation: ${e.message}`); }
}

async function ask(question, parentId = null) {
  const simulate = document.getElementById("simulate").value || null;
  const btn = document.getElementById("ask-btn");
  const progress = document.getElementById("progress");
  const text = document.getElementById("progress-text");
  hideError();
  btn.disabled = true;
  progress.hidden = false;
  const started = Date.now();
  const timer = setInterval(() => {
    text.textContent = `Investigating… the model is planning and running read-only queries (${Math.round((Date.now() - started) / 1000)}s).`;
  }, 1000);
  try {
    const inv = await api("/api/investigations", { method: "POST", body: JSON.stringify({ question, parent_id: parentId, simulate }) });
    renderInvestigation(inv, { scroll: true });
    history.replaceState(null, "", `#${inv.id}`);
    await refreshHistory();
  } catch (e) {
    showError(`The request failed: ${e.message}`);
  } finally {
    clearInterval(timer);
    btn.disabled = false;
    progress.hidden = true;
  }
}
function showError(msg) { const b = document.getElementById("error"); b.replaceChildren(el("span", { class: "icon" }, "✕"), el("div", {}, msg)); b.hidden = false; }
function hideError() { document.getElementById("error").hidden = true; }

/* ---------------------------------------------------------------- investigation */
function renderInvestigation(inv, { scroll = false } = {}) {
  state.current = inv;
  const root = document.getElementById("result");
  const rep = inv.report;
  const ver = inv.verification;
  root.replaceChildren(el("div", { class: "result" },
    resultHead(inv),
    statusBanner(inv),
    inv.simulation ? el("div", { class: "banner banner-simulated" }, el("span", { class: "icon" }, "◆"),
      el("div", {}, el("strong", {}, `SIMULATED run: scenario "${inv.simulation}"`),
        "The model responses below are scripted for demonstration. They are not real model output. The SQL ran for real against the read-only database.")) : null,
    rep ? answerCard(inv) : null,
    ver && ver.decomposition ? changeCard(ver.decomposition) : (ver ? totalsCard(ver) : null),
    rep ? factsCard(inv) : null,
    rep ? unsupportedBox(rep) : null,
    ver && ver.segments.length ? segmentsCard(ver) : null,
    el("div", { class: "two-col" }, assumptionsCard(inv), notesCard(inv)),
    queriesCard(inv),
    eventsCard(inv),
    followUpCard(inv),
    reproduceCard(inv),
  ));
  if (scroll) root.scrollIntoView({ behavior: "smooth", block: "start" });
}

function resultHead(inv) {
  const used = inv.budget.used, limit = inv.budget.limit;
  return el("div", { class: "card result-head" },
    el("div", {},
      el("h2", {}, inv.question),
      el("div", { class: "ids" },
        el("span", {}, `ID ${inv.id}`),
        inv.parent_id ? el("button", { type: "button", class: "ghost small", onclick: () => loadInvestigation(inv.parent_id) }, "↰ parent investigation") : null,
        ...inv.meta.labels.map((l) => el("span", { class: `badge ${l}`, title: "Origin of the model responses" }, LABEL_TEXT[l] || l)),
        el("span", {}, `${inv.meta.settings.model} · prompt ${inv.meta.prompt_version} · DB ${inv.meta.db_file}`))),
    el("div", { class: "actions" },
      el("div", { class: "budget", title: "Failed and rejected attempts count toward the limit" },
        el("span", {}, `Query attempts ${used}/${limit}`),
        el("span", { class: `meter ${used >= limit ? "full" : ""}`, role: "meter", "aria-valuemin": "0", "aria-valuemax": String(limit), "aria-valuenow": String(used) },
          el("span", { style: `width:${Math.min(100, (used / limit) * 100)}%` }))),
      el("a", { class: "ghost", href: `/api/investigations/${encodeURIComponent(inv.id)}/export.md`, download: `${inv.id}.md` }, "Export Markdown"),
      el("a", { class: "ghost", href: `/api/investigations/${encodeURIComponent(inv.id)}/export.json`, download: `${inv.id}.json` }, "Export JSON")));
}

function statusBanner(inv) {
  const st = STATUS[inv.status] || { icon: "?", title: inv.status };
  return el("div", { class: `banner banner-${inv.status}`, role: inv.status === "complete" ? "status" : "alert" },
    el("span", { class: "icon", "aria-hidden": "true" }, st.icon),
    el("div", {}, el("strong", {}, st.title), inv.status_reason ? el("span", {}, inv.status_reason) : null));
}

function rendered(r) {
  // A resolved text field: literal text + citation chips that open the cited query.
  const span = el("span");
  for (const seg of r.segments || []) {
    if (seg.type === "ref") {
      span.append(el("button", { type: "button", class: "ref", title: `${seg.query_id}.${seg.column}[${seg.row}] = ${seg.value}`,
                                 onclick: () => openQuery(seg.query_id) }, seg.display, el("sup", {}, seg.query_id)));
    } else span.append(document.createTextNode(seg.text));
  }
  return span;
}

function answerCard(inv) {
  const rep = inv.report;
  return el("section", { class: "card", "aria-labelledby": "answer-h" },
    el("h2", { id: "answer-h" }, "Answer"),
    el("p", { class: "headline" }, rendered(rep.headline)),
    el("p", { class: "facts-line" }, el("b", {}, "Periods (UTC, half-open: start included, end excluded): "),
      rep.periods.map((p) => `${p.label} = [${p.start}, ${p.end_exclusive})`).join(" · ")),
    el("p", { class: "facts-line" }, el("b", {}, "Unit: "), "integer USD cents (dollar values shown for readability). ",
      el("b", {}, "Figures: "), "every highlighted figure is an executed query result. Click it to inspect the query."),
    rep.contribution && rep.contribution.template ? el("p", {}, el("b", {}, "How gross sales and refunds contribute: "), rendered(rep.contribution)) : null);
}

/* ---------------------------------------------------------------- change: KPI row + bridge chart + table */
function changeCard(d) {
  const b = d.baseline, c = d.comparison, ch = d.changes;
  const kpi = (label, key) => el("div", { class: "kpi" },
    el("div", { class: "label" }, `${label} · ${c.label}`),
    el("div", { class: "value" }, cents(c[key])),
    el("div", { class: "delta" }, el("b", {}, cents(ch[key], true)), ` vs ${b.label} (${cents(b[key])})`));
  return el("section", { class: "card", "aria-labelledby": "change-h" },
    el("h2", { id: "change-h" }, "How the net change breaks down",
      el("span", { class: "sub" }, "app-verified with canonical SQL (query V1)")),
    el("div", { class: "kpis" }, kpi("Gross sales", "gross_cents"), kpi("Refunds", "refunds_cents"), kpi("Net sales", "net_cents")),
    bridgeChart(d),
    el("p", { class: "identity" }, "Net change = gross change − refunds change: ",
      el("b", {}, `${cents(ch.gross_cents, true)} − (${cents(ch.refunds_cents, true)}) = ${cents(ch.net_cents, true)}`),
      d.identity_holds ? " ✓" : " ✕ (identity does not hold; see warnings)"),
    el("div", { class: "table-scroll", style: "margin-top:12px" },
      el("table", { class: "data", "aria-label": "Change table" },
        el("thead", {}, el("tr", {}, el("th", {}, "Metric"), el("th", { class: "num" }, b.label), el("th", { class: "num" }, c.label), el("th", { class: "num" }, "Change"))),
        el("tbody", {}, ...[["Gross sales", "gross_cents"], ["Refunds", "refunds_cents"], ["Net sales", "net_cents"]].map(([name, key]) =>
          el("tr", {}, el("td", {}, name), el("td", { class: "num" }, centsFull(b[key])), el("td", { class: "num" }, centsFull(c[key])),
            el("td", { class: "num" }, centsFull(ch[key], true))))))));
}

function niceStep(range, target = 5) {
  const raw = range / target, mag = 10 ** Math.floor(Math.log10(raw || 1)), n = raw / mag;
  return (n <= 1 ? 1 : n <= 2 ? 2 : n <= 2.5 ? 2.5 : n <= 5 ? 5 : 10) * mag;
}
const compact = (v) => (Math.abs(v) >= 10000 ? `${sign(v)}${Math.abs(v) / 1000}K` : `${sign(v)}${int(v)}`);

function bridgeChart(d) {
  const a = d.baseline.net_cents, g = d.changes.gross_cents, r = d.changes.refunds_cents, z = d.comparison.net_cents;
  const bars = [
    { kind: "total", from: 0, to: a, value: a, l1: "Net sales", l2: d.baseline.label, tip: `Net sales, ${d.baseline.label}` },
    { kind: g >= 0 ? "up" : "down", from: a, to: a + g, value: g, l1: "Gross sales", l2: `${cents(g, true)} change`,
      tip: `Gross sales ${g >= 0 ? "rose" : "fell"} by ${int(g)} cents, which ${g >= 0 ? "raises" : "lowers"} net by the same amount` },
    { kind: -r >= 0 ? "up" : "down", from: a + g, to: a + g - r, value: -r, l1: "Refunds", l2: `${cents(r, true)} change`,
      tip: `Refunds ${r >= 0 ? "rose" : "fell"} by ${int(r)} cents, which ${r >= 0 ? "lowers" : "raises"} net by the same amount` },
    { kind: "total", from: 0, to: z, value: z, l1: "Net sales", l2: d.comparison.label, tip: `Net sales, ${d.comparison.label}` },
  ];
  const W = 680, H = 320, m = { l: 64, r: 16, t: 28, b: 56 };
  const lo = Math.min(0, ...bars.flatMap((x) => [x.from, x.to])), hi = Math.max(0, ...bars.flatMap((x) => [x.from, x.to]));
  const step = niceStep(hi - lo || 1);
  const y0 = Math.floor(lo / step) * step, y1 = Math.ceil(hi / step) * step || step;
  const y = (v) => m.t + (H - m.t - m.b) * (1 - (v - y0) / (y1 - y0));
  const band = (W - m.l - m.r) / bars.length, bw = 24;
  const root = svg("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": "Bridge chart from baseline net sales to comparison net sales", style: `max-width:${W}px` });

  for (let v = y0; v <= y1 + 1e-9; v += step) {  // hairline grid + ticks
    root.append(svg("line", { x1: m.l, x2: W - m.r, y1: y(v), y2: y(v), stroke: v === 0 ? "var(--axis)" : "var(--grid)", "stroke-width": 1 }));
    root.append(svg("text", { x: m.l - 8, y: y(v) + 4, "text-anchor": "end", "font-size": 11, fill: "var(--ink-2)", style: "font-variant-numeric:tabular-nums" }, compact(v)));
  }
  root.append(svg("text", { x: 14, y: m.t + (H - m.t - m.b) / 2, transform: `rotate(-90 14 ${m.t + (H - m.t - m.b) / 2})`, "text-anchor": "middle", "font-size": 11, fill: "var(--ink-2)" }, "USD cents"));

  const tip = document.getElementById("tooltip");
  bars.forEach((bar, i) => {
    const cx = m.l + band * i + band / 2, x = cx - bw / 2;
    const ys = y(bar.from), ye = y(bar.to);
    const color = bar.kind === "total" ? "var(--viz-total)" : bar.kind === "up" ? "var(--viz-up)" : "var(--viz-down)";
    if (i < bars.length - 1) {  // connector at the running level
      const level = bar.kind === "total" ? bar.to : bar.to;
      root.append(svg("line", { x1: cx + bw / 2, x2: cx + band - bw / 2, y1: y(level), y2: y(level), stroke: "var(--axis)", "stroke-width": 1 }));
    }
    if (Math.abs(ye - ys) >= 0.5) root.append(svg("path", { d: barPath(x, bw, ys, ye, 4), fill: color, class: "bar" }));
    const up = ye <= ys;  // label beyond the data end
    root.append(svg("text", { x: cx, y: up ? ye - 7 : ye + 15, "text-anchor": "middle", "font-size": 12, "font-weight": 650, fill: "var(--ink)" },
      bar.kind === "total" ? int(bar.value) : `${sign(bar.value, true)}${int(bar.value)}`));
    root.append(svg("text", { x: cx, y: H - m.b + 18, "text-anchor": "middle", "font-size": 12, fill: "var(--ink)" }, bar.l1));
    root.append(svg("text", { x: cx, y: H - m.b + 34, "text-anchor": "middle", "font-size": 11, fill: "var(--ink-2)" }, bar.l2));
    const hit = svg("rect", { x: cx - band / 2 + 4, y: m.t, width: band - 8, height: H - m.t - m.b, fill: "transparent", tabindex: 0,
                              "aria-label": `${bar.tip}: ${bar.kind === "total" ? cents(bar.value) : cents(bar.value, true)}` });
    const show = (evt) => {
      tip.replaceChildren(el("div", { class: "tv" }, bar.kind === "total" ? centsFull(bar.value) : centsFull(bar.value, true)), el("div", { class: "tl" }, bar.tip));
      tip.hidden = false;
      const rect = evt.target.getBoundingClientRect();
      const px = evt.clientX ?? rect.left + rect.width / 2, py = evt.clientY ?? rect.top + 20;
      tip.style.left = `${Math.min(px + 14, window.innerWidth - 300)}px`;
      tip.style.top = `${py + 14}px`;
    };
    hit.addEventListener("pointermove", show);
    hit.addEventListener("focus", show);
    hit.addEventListener("pointerleave", () => { tip.hidden = true; });
    hit.addEventListener("blur", () => { tip.hidden = true; });
    root.append(hit);
  });

  const legend = el("div", { class: "chart-legend", "aria-hidden": "true" },
    el("span", {}, el("span", { class: "sw", style: "background:var(--viz-total)" }), "Net sales (total)"),
    el("span", {}, el("span", { class: "sw", style: "background:var(--viz-up)" }), "Raises net"),
    el("span", {}, el("span", { class: "sw", style: "background:var(--viz-down)" }), "Lowers net"));
  return el("div", { class: "chart-wrap" }, legend, root);
}

function barPath(x, w, yStart, yEnd, radius) {
  // 4px rounded data end, square at the start (baseline or running level)
  const h = Math.abs(yEnd - yStart), r = Math.min(radius, h / 2, w / 2);
  if (yEnd < yStart) return `M${x},${yStart} V${yEnd + r} Q${x},${yEnd} ${x + r},${yEnd} H${x + w - r} Q${x + w},${yEnd} ${x + w},${yEnd + r} V${yStart} Z`;
  return `M${x},${yStart} V${yEnd - r} Q${x},${yEnd} ${x + r},${yEnd} H${x + w - r} Q${x + w},${yEnd} ${x + w},${yEnd - r} V${yStart} Z`;
}

function totalsCard(ver) {
  return el("section", { class: "card" }, el("h2", {}, "Totals", el("span", { class: "sub" }, "app-verified with canonical SQL (query V1)")),
    dataTable(["period", "start", "end_exclusive", "gross_cents", "refunds_cents", "net_cents"],
      ver.totals.map((t) => [t.label, t.start, t.end_exclusive, t.gross_cents, t.refunds_cents, t.net_cents])));
}

/* ---------------------------------------------------------------- facts, unsupported, segments */
function factsCard(inv) {
  return el("section", { class: "card", "aria-labelledby": "facts-h" },
    el("h2", { id: "facts-h" }, "Observed facts", el("span", { class: "sub" }, "only what the executed queries show")),
    el("ul", { class: "plain" }, ...inv.report.observed_facts.map((f) =>
      el("li", {}, rendered(f), el("span", { class: "qids" }, `(${f.query_ids.join(", ")})`)))));
}

function unsupportedBox(rep) {
  return el("section", { class: "unsupported", "aria-labelledby": "unsup-h" },
    el("h3", { id: "unsup-h" }, "⚠ Not supported by the data: untested explanations"),
    el("p", {}, "The records contain amounts and dates only. They do not record why customers requested refunds. These are possibilities, not findings."),
    el("ul", { class: "plain" }, ...rep.unsupported_explanations.map((s) => el("li", {}, s))));
}

function segmentsCard(ver) {
  const ok = !ver.consistency_problems.length;
  return el("section", { class: "card" },
    el("h2", {}, "Breakdown by customer segment", el("span", { class: "sub" }, "app-verified (query V2); a refund counts toward the segment of the original order's customer")),
    dataTable(["period", "segment", "gross_cents", "refunds_cents", "net_cents"],
      ver.segments.map((s) => [s.period, s.segment, s.gross_cents, s.refunds_cents, s.net_cents])),
    el("p", { class: "identity" }, ok ? "✓ Segments add up to the period totals for gross, refunds and net."
                                       : `✕ Inconsistent: ${ver.consistency_problems.join("; ")}`));
}

function dataTable(columns, rows) {
  const isNum = (v) => typeof v === "number";
  return el("div", { class: "table-scroll" }, el("table", { class: "data" },
    el("thead", {}, el("tr", {}, ...columns.map((c, i) => el("th", { class: rows.length && isNum(rows[0][i]) ? "num" : "" }, c)))),
    el("tbody", {}, rows.length ? rows.map((r) => el("tr", {}, ...r.map((v) => el("td", { class: isNum(v) ? "num" : "" },
      v === null ? "NULL" : isNum(v) && Number.isInteger(v) ? v.toLocaleString("en-US") : String(v)))))
      : el("tr", {}, el("td", { colspan: String(columns.length), class: "muted" }, "0 rows (empty result)")))));
}

/* ---------------------------------------------------------------- assumptions, notes, queries, log */
function assumptionsCard(inv) {
  const rep = inv.report || {};
  return el("section", { class: "card" },
    el("h2", {}, "Assumptions & definitions"),
    el("ul", { class: "plain" }, ...inv.standard_assumptions.map((s) => el("li", {}, s)),
      ...(rep.assumptions || []).map((s) => el("li", {}, el("span", { class: "badge" }, "model"), " ", s))),
    el("details", { class: "block" }, el("summary", {}, "Metric definitions given to the model"),
      el("div", { class: "body" }, el("ol", { class: "plain" }, ...inv.definitions.map((d) => el("li", {}, d))))));
}

function notesCard(inv) {
  const lims = [...((inv.report || {}).limitations || []), ...(inv.app_limitations || [])];
  return el("section", { class: "card" },
    el("h2", {}, "Limitations & validation"),
    lims.length ? el("ul", { class: "plain" }, ...lims.map((s) => el("li", {}, s))) : el("p", { class: "muted" }, "No limitations reported."),
    inv.warnings.length ? el("div", {}, el("h3", { class: "card-title", style: "margin-top:10px" }, "Validation warnings"),
      el("ul", { class: "plain" }, ...inv.warnings.map((w) => el("li", {}, w))))
      : el("p", { class: "muted" }, "✓ No validation warnings. Every figure resolved to an executed query result."),
    dataChecks(inv.data_checks));
}

function dataChecks(dc) {
  if (!dc) return null;  // reports saved before data checks existed
  const failed = dc.checks.filter((c) => !c.ok);
  return el("details", { class: "block" },
    el("summary", {}, el("span", { class: "summary-text" },
      failed.length ? `✗ Data checks: ${failed.length} of ${dc.total} failed`
                    : `✓ Data checks: ${dc.passed}/${dc.total} passed (relationships, integer cents, dates, refunds ≤ order)`)),
    el("div", { class: "body" }, el("ul", { class: "plain" }, ...dc.checks.map((c) =>
      el("li", {}, `${c.ok ? "✓" : "✗"} ${c.name}`, c.ok ? "" : ` (${c.error || c.count + " row(s)"})`)))));
}

function queriesCard(inv) {
  const model = inv.queries.filter((q) => q.source === "model").length;
  return el("section", { class: "card", "aria-labelledby": "queries-h" },
    el("h2", { id: "queries-h" }, "Executed SQL and results",
      el("span", { class: "sub" }, `${model} model attempt(s), counted toward the limit · V1/V2 = app verification, not counted`)),
    ...inv.queries.map((q) => queryBlock(q)),
    inv.queries.length ? null : el("p", { class: "muted" }, "No queries were executed."));
}

function queryBlock(q) {
  const res = q.result || {};
  const statusClass = q.status === "ok" ? "status-ok" : q.status === "not_executed" ? "status-warn" : "status-bad";
  const body = el("div", { class: "body" },
    el("pre", { class: "sql" }, q.sql || "(no SQL)"),
    q.status === "ok" ? dataTable(res.columns || [], res.rows || [])
                      : el("div", { class: "error-box" }, `${q.status}: ${res.error || ""}`),
    ...(res.warnings || []).map((w) => el("p", { class: "muted" }, `warning: ${w}`)),
    q.status === "ok" ? el("p", { class: "muted" }, `${res.row_count} row(s)${res.truncated ? " (truncated)" : ""} · ${res.elapsed_ms} ms · ${q.executed_at}`) : null);
  return el("details", { class: "block", id: `query-${q.query_id}`, open: q.status !== "ok" && q.source === "model" },
    el("summary", {},
      el("span", { class: "qid" }, q.query_id),
      el("span", { class: `badge ${statusClass}` }, q.status.replaceAll("_", " ")),
      el("span", { class: `badge ${q.source === "model" ? q.triggered_by_label : ""}` },
        q.source === "model" ? `model · attempt ${q.attempt} · ${q.triggered_by_label}` : "app verification"),
      q.purpose ? el("span", { class: "purpose" }, q.purpose) : null),
    body);
}

function openQuery(qid) {
  const block = document.getElementById(`query-${qid}`);
  if (!block) return;
  block.open = true;
  block.scrollIntoView({ behavior: "smooth", block: "center" });
  block.classList.add("flash");
  setTimeout(() => block.classList.remove("flash"), 1600);
}

function eventsCard(inv) {
  if (!inv.events.length) return null;
  return el("section", { class: "card" }, el("h2", {}, "Investigation log"),
    el("ol", { class: "log" }, ...inv.events.map((e) => el("li", {}, el("span", { class: "kind" }, `[${e.kind}] `), e.message))));
}

function followUpCard(inv) {
  const cfg = state.config;
  const suggestions = cfg.recorded_cases.filter((c) => c.parent_case && c.same_db &&
    cfg.recorded_cases.some((p) => p.case === c.parent_case && p.question === inv.question));
  const input = el("input", { type: "text", maxlength: "500", "aria-label": "Follow-up question",
                              placeholder: "e.g. Break that change down by customer segment." });
  return el("section", { class: "card followup" },
    el("h2", {}, "Ask a follow-up", el("span", { class: "sub" }, "uses this investigation as context; gets a fresh budget of 6 queries")),
    el("form", { onsubmit: (e) => { e.preventDefault(); if (input.value.trim()) ask(input.value.trim(), inv.id); } },
      input, el("button", { type: "submit", class: "primary" }, "Follow up")),
    suggestions.length ? el("div", { class: "chips" }, ...suggestions.map((s) =>
      el("button", { type: "button", class: "chip", onclick: () => { input.value = s.question; } }, s.question,
        el("span", { class: "tag" }, "(recorded follow-up)")))) : null);
}

function reproduceCard(inv) {
  const recs = inv.model_calls.filter((c) => c.recording).map((c) => `replays/${c.recording}`);
  return el("section", { class: "card" }, el("h2", {}, "Reproduce"),
    el("p", { class: "muted" }, `Database ${inv.meta.db_file} · sha256 ${inv.meta.db_sha256.slice(0, 16)}… · rows ${JSON.stringify(inv.meta.row_counts)}`),
    inv.simulation
      ? el("p", { class: "muted" }, `Re-run: python -m investigator ask "${inv.question}" --simulate ${inv.simulation}`)
      : el("p", { class: "muted" }, `Replay without an API key: LLM_MODE=replay, then ask the same question${inv.parent_id ? " as a follow-up of the same parent" : ""}. `,
          recs.length ? `Real responses used: ${recs.join(", ")}` : "No recorded model responses."),
    el("p", { class: "muted" }, "The Markdown export contains the question, definitions, assumptions, every query with its result, and the explanation."));
}

/* ---------------------------------------------------------------- boot */
async function boot() {
  try {
    state.config = await api("/api/config");
    renderRuntime(state.config);
  } catch (e) { showError(`Could not load configuration: ${e.message}`); return; }
  document.getElementById("ask-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const q = document.getElementById("question").value.trim();
    if (q) ask(q, null);
  });
  document.getElementById("new-btn").addEventListener("click", () => {
    state.current = null;
    document.getElementById("result").replaceChildren();
    document.getElementById("question").value = "";
    history.replaceState(null, "", "#");
    refreshHistory();
    document.getElementById("question").focus();
  });
  await refreshHistory();
  const id = decodeURIComponent(location.hash.slice(1));
  if (id) loadInvestigation(id);
}
boot();
