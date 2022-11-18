"use strict";

const $ = (id) => document.getElementById(id);
const data = JSON.parse($("payload").textContent);
const rows = data.book.ledger;
const events = data.book.events;
const research = data.research;
const sessionDates = rows.map((row) => row.date);
const formatter = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" });
const compact = new Intl.NumberFormat("en-US", { notation: "compact", maximumFractionDigits: 2 });
const money = (ticks) => formatter.format(ticks / 10000);
const rate = (value) => value == null ? "—" : (100 * value).toFixed(2) + "%";
const number = (value) => value == null ? "—" : Number(value).toFixed(2);
const origin = data.plan.initial_cash;
const labels = {
  learned: "Learned ensemble", risk_passive: "Risk-targeted passive", market: "Market proxy",
  sector: "Sector basket", relative_momentum: "Sector momentum", absolute_momentum: "Time-series momentum",
  reversal: "Short-term reversal", equal_selected: "Equal-weight selection", randomized: "Randomized signal",
  lagged: "Delayed signal", shuffled_membership: "Shuffled score assignment", double_cost: "Double costs",
  slow_arrival: "Longer arrival delay",
};
let current = rows.length - 1;
let active = "overview";
let limit = 0;
let page = 0;
const pageSize = 40;
let domain = { lower: 0, upper: current, left: 56, width: 0 };

function add(parent, tag, text, className) {
  const element = document.createElement(tag);
  if (text !== undefined) element.textContent = text;
  if (className) element.className = className;
  parent.append(element);
  return element;
}

function table(parent, header, values, empty, numeric = []) {
  parent.replaceChildren();
  if (!values.length) {
    add(parent, "p", empty, "empty");
    return;
  }
  const element = add(parent, "table");
  const head = add(add(element, "thead"), "tr");
  header.forEach((title, i) => {
    const cell = add(head, "th", title, numeric.includes(i) ? "num" : "");
    cell.scope = "col";
  });
  const body = add(element, "tbody");
  for (const valuesRow of values) {
    const tr = add(body, "tr");
    valuesRow.forEach((value, i) => {
      const cell = add(tr, "td", undefined, numeric.includes(i) ? "num" : "");
      if (Array.isArray(value)) {
        add(cell, "span", value[0]);
        add(cell, "small", value[1]);
      } else {
        cell.textContent = value;
      }
    });
  }
}

function metric(label, value, detail, style) {
  const group = add($("summary"), "div", undefined, "metric");
  add(group, "span", label);
  add(group, "strong", value, style);
  add(group, "em", detail);
}

function overview() {
  const row = rows[current];
  $("summary").replaceChildren();
  const gain = row.equity / origin - 1;
  metric("Net account value", money(row.equity), "Marked at session close");
  metric("After-cost return", rate(gain), "Since run start", gain < 0 ? "down" : "up");
  metric("Invested exposure", money(row.exposure), rate(row.exposure / row.equity) + " of account value");
  metric("Settled cash", money(row.cash), "Available for orders");
  $("position-count").textContent = row.positions.length + " open";
  table($("positions"), ["Instrument", "Shares", "Mark", "Value"], row.positions.map((item) =>
    [[item.symbol, item.sid], item.shares, [money(item.mark), item.mark_date], money(item.value)]),
  "No open positions on this session.", [1, 2, 3]);
  $("cash").replaceChildren();
  for (const [label, key] of [
    ["Unsettled sales", "unsettled"], ["Receivables", "receivable"], ["Realized gain", "realized"],
    ["Dividend income", "income"], ["Cash interest", "carry"], ["Execution costs", "cost"],
  ]) {
    const div = add($("cash"), "div");
    add(div, "dt", label);
    add(div, "dd", money(row[key]));
  }
  draw();
}

function draw() {
  const canvas = $("curve");
  const box = canvas.getBoundingClientRect();
  if (!box.width) return;
  const dpr = window.devicePixelRatio || 1;
  canvas.width = Math.round(box.width * dpr);
  canvas.height = Math.round(box.height * dpr);
  const ctx = canvas.getContext("2d");
  ctx.scale(dpr, dpr);
  const ref = research ? research.reference_curves.risk_passive : [];
  const upper = limit ? Math.min(rows.length - 1, Math.max(current, limit - 1)) : rows.length - 1;
  const lower = limit ? Math.max(0, upper - limit + 1) : 0;
  const main = rows.slice(lower, upper + 1).map((r) => r.equity);
  const baseline = ref.slice(lower, upper + 1).map((r) => r[1]);
  const minimum = Math.min(...main, ...baseline), maximum = Math.max(...main, ...baseline);
  const span = Math.max(maximum - minimum, 10000);
  const width = box.width - 68, left = 55, height = box.height - 39, top = 11;
  domain = { lower, upper, left, width };
  const y = (v) => top + height * (1 - (v - minimum + span * 0.08) / (span * 1.16));
  const x = (i) => left + width * (i - lower) / Math.max(1, upper - lower);
  ctx.font = "11px system-ui";
  ctx.fillStyle = "#c9dad5";
  ctx.strokeStyle = "#315053";
  ctx.lineWidth = 1;
  for (let i = 0; i < 4; i++) {
    const value = minimum + span * i / 3;
    const py = y(value);
    ctx.beginPath(); ctx.moveTo(left, py); ctx.lineTo(box.width - 12, py); ctx.stroke();
    ctx.fillText("$" + compact.format(value / 10000), 0, py + 3);
  }
  const stops = box.width < 490 ? 3 : 5;
  for (let i = 0; i < stops; i++) {
    const idx = Math.round(lower + (upper - lower) * i / (stops - 1));
    const stamp = sessionDates[idx];
    const labelWidth = ctx.measureText(stamp).width;
    ctx.fillText(stamp, Math.min(box.width - labelWidth - 1, Math.max(1, x(idx) - labelWidth / 2)), box.height - 8);
  }
  function series(points, color, stroke) {
    ctx.beginPath();
    points.forEach((v, i) => i === 0 ? ctx.moveTo(x(lower + i), y(v)) : ctx.lineTo(x(lower + i), y(v)));
    if (stroke) {
      ctx.strokeStyle = color;
      ctx.lineWidth = stroke;
      ctx.stroke();
    } else {
      ctx.lineTo(x(upper), top + height);
      ctx.lineTo(x(lower), top + height);
      ctx.closePath();
      const gradient = ctx.createLinearGradient(0, top, 0, top + height);
      gradient.addColorStop(0, "#78e8c93d");
      gradient.addColorStop(1, "#78e8c902");
      ctx.fillStyle = gradient;
      ctx.fill();
    }
  }
  series(main, "", 0);
  if (baseline.length) series(baseline, "#e3bd85", 1.2);
  series(main, "#79e8ca", 2.5);
  const cursor = x(current);
  ctx.strokeStyle = "#d4f9ea91";
  ctx.lineWidth = 1;
  ctx.beginPath(); ctx.moveTo(cursor, top); ctx.lineTo(cursor, top + height); ctx.stroke();
  ctx.beginPath(); ctx.arc(cursor, y(rows[current].equity), 4, 0, Math.PI * 2);
  ctx.fillStyle = "#b5ffe8"; ctx.fill();
  canvas.setAttribute("aria-label", "Account value on " + sessionDates[current] + ": " + money(rows[current].equity));
}

function eventDetail(v) {
  if (v.kind === "fill") return [v.side + " " + v.qty + " @ " + money(v.price), v.phase + " · " + v.time];
  if (v.kind === "submit") return v.side + " " + v.qty + " · " + v.phase + " · " + v.ttl + " sessions";
  if (v.kind === "cancel") return v.reason.replaceAll("_", " ") + " · " + v.remaining + " remaining";
  if (v.kind === "action") return [v.action + " · " + v.before + " → " + v.after + " shares",
    v.child ? v.converted + " → " + v.child + " · " + money(v.cash) : money(v.cash)];
  return money(v.cash);
}

function journal() {
  const type = $("event-type").value;
  const scope = $("scope").value;
  const search = $("query").value.trim().toLowerCase();
  const matching = events.filter((event) => (scope === "all" || event.date === sessionDates[current])
    && (!type || type === event.kind)
    && (!search || [event.sid, event.id, event.ref].some((v) => v && v.toLowerCase().includes(search))));
  const last = Math.max(0, Math.ceil(matching.length / pageSize) - 1);
  page = Math.min(page, last);
  $("event-count").textContent = matching.length + " events";
  $("page-number").textContent = "Page " + (page + 1) + " of " + (last + 1);
  $("previous-page").disabled = page === 0;
  $("next-page").disabled = page === last;
  table($("journal"), ["Session", "Event", "Instrument", "Reference", "Details", "Fee"],
    matching.slice(page * pageSize, (page + 1) * pageSize).map((v) =>
      [v.date, v.kind.replaceAll("_", " "), v.sid || "—", v.id || v.ref || "—",
        eventDetail(v), v.kind === "fill" ? money(v.fee) : "—"]), "No matching events.", [5]);
}

function researchPage() {
  if (!research) return;
  const confidence = research.primary_inference;
  $("inference").textContent = confidence.quarters + " paired quarters · one-sided 95% lower log excess "
    + rate(confidence.lower_95_log_excess) + " · "
    + (research.risk_match.comparable ? "Risk match within thresholds" : "Risk match outside thresholds");
  table($("modes"), ["Policy", "Net", "Drawdown", "Annual vol.", "Market beta", "Idle cash", "Costs", "Fills"],
    Object.entries(research.modes).sort(([a], [b]) => Object.keys(labels).indexOf(a) - Object.keys(labels).indexOf(b))
      .map(([key, v]) => [labels[key], rate(v.net), rate(v.drawdown), rate(v.annual_volatility),
        number(v.beta), rate(v.mean_idle_cash), money(v.cost_ticks), v.fills]), "", [1, 2, 3, 4, 5, 6, 7]);
  table($("windows"), ["Start", "End", "Learned", "Risk passive"], research.heldout.map((item) =>
    [item.start, item.end, rate(item.learned.net), rate(item.risk_passive.net)]), "", [2, 3]);
  table($("regimes"), ["Regime", "Learned", "Risk passive"], Object.entries(research.regimes).map(([key, v]) =>
    [key, rate(v.learned.net), rate(v.risk_passive.net)]), "", [1, 2]);
  const latest = research.rebalance.decisions.findLast((item) => item.date <= sessionDates[current]);
  const forecasts = latest ? research.rebalance.forecasts.filter((item) => item.date === latest.date) : [];
  $("forecast-date").textContent = latest ? latest.date + " · " + latest.eligible + " eligible" : "";
  table($("forecasts"), ["Instrument", "P(beat market)", "Target weight", "Trailing beta"], forecasts.map((v) =>
    [v.sid, rate(v.probability), rate(v.weight), number(v.trailing_beta)]), "No forecast available yet.", [1, 2, 3]);
}

function refresh(announce = false) {
  const key = sessionDates[current];
  $("session").value = key;
  $("playhead").value = current;
  $("playhead").setAttribute("aria-valuetext", key);
  $("prior").disabled = current === 0;
  $("next").disabled = current === rows.length - 1;
  $("schedule").textContent = data.sessions[key] === "13:00" ? "Early close · 13:00 ET" : "Regular close · 16:00 ET";
  if (active === "overview") overview();
  if (active === "ledger") journal();
  if (active === "research") researchPage();
  if (announce) $("notice").textContent = "Showing session " + key;
}

function seek(index) {
  current = Math.max(0, Math.min(rows.length - 1, index));
  page = 0;
  refresh(true);
}

$("origin").textContent = data.kind === "synthetic" ? "Synthetic " + (research ? "diagnostic" : "fixture")
  : "Licensed input · provenance declared";
$("coverage").textContent = sessionDates[0] + " to " + sessionDates.at(-1);
$("run-id").textContent = "Run " + data.run_id;
$("status").textContent = data.kind === "synthetic" ? "Authored data for simulation verification. No historical returns."
  : "Results depend on supplied data, rights and execution assumptions.";
$("research-tab").hidden = !research;
$("session").min = sessionDates[0];
$("session").max = sessionDates.at(-1);
$("playhead").max = rows.length - 1;
const legend = $("legend");
add(add(legend, "span"), "i").after(document.createTextNode(" Portfolio"));
if (research) add(add(legend, "span"), "i", undefined, "reference").after(document.createTextNode(" Risk passive"));
for (const event of [...new Set(events.map((row) => row.kind))].sort()) {
  add($("event-type"), "option", event.replaceAll("_", " ")).value = event;
}
document.querySelectorAll("[data-tab]").forEach((button) => button.addEventListener("click", () => {
  active = button.dataset.tab;
  document.querySelectorAll("[data-tab]").forEach((item) => {
    item.setAttribute("aria-pressed", String(item === button));
    $(item.dataset.tab).hidden = item !== button;
  });
  refresh();
}));
document.querySelectorAll("[data-limit]").forEach((button) => button.addEventListener("click", () => {
  limit = Number(button.dataset.limit);
  document.querySelectorAll("[data-limit]").forEach((item) => item.setAttribute("aria-pressed", String(item === button)));
  draw();
}));
$("session").addEventListener("change", () => {
  const target = $("session").value;
  const exact = sessionDates.indexOf(target);
  if (exact >= 0) seek(exact);
  else {
    $("session").value = sessionDates[current];
    $("schedule").textContent = target ? "No session on " + target : "Enter a trading session";
    $("notice").textContent = "Invalid session date. The previous selection is retained.";
  }
});
$("playhead").addEventListener("input", () => seek(Number($("playhead").value)));
$("prior").addEventListener("click", () => seek(current - 1));
$("next").addEventListener("click", () => seek(current + 1));
$("curve").addEventListener("click", (e) => {
  const proportion = Math.min(1, Math.max(0, (e.offsetX - domain.left) / domain.width));
  seek(domain.lower + Math.round((domain.upper - domain.lower) * proportion));
});
for (const filter of ["scope", "event-type", "query"]) {
  $(filter).addEventListener(filter === "query" ? "input" : "change", () => { page = 0; journal(); });
}
$("previous-page").addEventListener("click", () => { page -= 1; journal(); });
$("next-page").addEventListener("click", () => { page += 1; journal(); });
window.addEventListener("resize", () => { if (active === "overview") draw(); });
refresh();
