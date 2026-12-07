/* HealthTrack frontend: vanilla JS. All user text is written with textContent (never innerHTML). */
"use strict";

const MAX_LEN = 500;
const PAGE_SIZE = 10;
const $ = (id) => document.getElementById(id);
const state = {
  patient: "PAT001", submitting: false, chart: null, trends: null,
  page: null,        // null = "jump to the newest (last) page" on the next load
  totalLogs: 0, rows: [], tz: "utc",
};

/** Severity wording is self-reported intensity, not clinical urgency. */
function severityInfo(value) {
  if (value <= 3) return { label: "Mild", cls: "low" };
  if (value <= 6) return { label: "Moderate", cls: "mid" };
  return { label: "Strong", cls: "high" };
}

async function apiRaw(path, options) {
  let response;
  try {
    response = await fetch(path, options);
  } catch (e) {
    throw Object.assign(new Error("Cannot reach the server. Check your connection."), { kind: "network" });
  }
  let body = null;
  try { body = await response.json(); } catch (e) { /* non-JSON body */ }
  if (response.status === 422) {
    const errors = body && Array.isArray(body.errors) ? body.errors : [];
    throw Object.assign(new Error("Please fix the highlighted input."), { kind: "validation", errors });
  }
  if (!response.ok) {
    throw Object.assign(new Error("The server had a problem. Please try again."), { kind: "server" });
  }
  if (body === null) throw Object.assign(new Error("Unexpected response from the server."), { kind: "invalid" });
  return { body, response };
}
async function api(path, options) { return (await apiRaw(path, options)).body; }
const base = () => `/api/patients/${encodeURIComponent(state.patient)}/symptoms`;

/* ---------- rendering ---------- */
/* ---------- time display (storage and chart stay UTC; only the table can switch) ---------- */
function formatMoment(iso) {
  if (state.tz === "local") {
    const d = new Date(String(iso).replace(/(\.\d{3})\d*Z$/, "$1Z")); // trim microseconds for JS Date
    if (!Number.isNaN(d.getTime())) {
      return { date: d.toLocaleDateString("en-CA"), time: d.toLocaleTimeString("en-GB") };
    }
  }
  const [date, time] = String(iso).replace("Z", "").split("T");
  return { date, time: (time || "").slice(0, 8) };
}

/* ---------- history rendering + paging ---------- */
function totalPages() { return Math.max(1, Math.ceil(state.totalLogs / PAGE_SIZE)); }

function drawHistory() {
  const rows = state.rows;
  const label = state.tz === "local" ? "local" : "UTC";
  $("th-date").textContent = `Date (${label})`;
  $("th-time").textContent = `Time (${label})`;
  $("tz-note").textContent = `Times shown in ${state.tz === "local" ? "your local time" : "UTC"}.`;
  $("history-loading").hidden = true;
  $("history-empty").hidden = state.totalLogs > 0 || rows.length > 0;
  $("history-wrap").hidden = rows.length === 0;
  const tbody = $("history-body");
  tbody.replaceChildren();
  for (const [i, row] of rows.entries()) {
    const tr = document.createElement("tr");
    const { date, time } = formatMoment(row.created_at);
    const info = severityInfo(row.severity);
    [(state.page - 1) * PAGE_SIZE + i + 1, date, time, row.description].forEach((text, j) => {
      const td = document.createElement("td");
      td.textContent = String(text);
      if (j === 3) td.className = "desc";
      tr.appendChild(td);
    });
    const sev = document.createElement("td");
    const badge = document.createElement("span");
    badge.className = `badge ${info.cls}`;
    badge.textContent = `${row.severity} · ${info.label}`;
    sev.appendChild(badge);
    tr.appendChild(sev);
    tbody.appendChild(tr);
  }
  const pages = totalPages();
  $("pager").hidden = state.totalLogs <= PAGE_SIZE;
  $("page-label").textContent = `Page ${state.page} of ${pages} · ${state.totalLogs} entries`;
  $("prev-page").disabled = state.page <= 1;
  $("next-page").disabled = state.page >= pages;
}

function renderHistory(rows) {
  if (!Array.isArray(rows)) throw Object.assign(new Error("Unexpected history format."), { kind: "invalid" });
  state.rows = rows;
  drawHistory();
}

function readTotal(response, fallback) {
  const header = response.headers.get("X-Total-Count");
  const value = header === null ? NaN : Number(header);
  return Number.isFinite(value) ? value : fallback;
}

/** Loads the current page. On first load (page === null) it finds the last page so the newest entries show. */
async function loadHistory() {
  if (state.page === null) {
    const probe = await apiRaw(`${base()}?limit=1`);
    state.totalLogs = readTotal(probe.response, 0);
    state.page = totalPages();
  }
  const offset = (state.page - 1) * PAGE_SIZE;
  const { body, response } = await apiRaw(`${base()}?limit=${PAGE_SIZE}&offset=${offset}`);
  state.totalLogs = readTotal(response, Array.isArray(body) ? body.length : 0);
  return body;
}

function renderTrends(data) {
  if (!data || !Array.isArray(data.daily_trends) || !data.summary) {
    throw Object.assign(new Error("Unexpected analytics format."), { kind: "invalid" });
  }
  state.trends = data;
  const s = data.summary;
  $("stat-total").textContent = s.total_logs;
  $("stat-average").textContent = s.average_severity === null ? "–" : s.average_severity.toFixed(1);
  $("stat-highest").textContent = s.highest_severity === null ? "–" : s.highest_severity;
  const days = data.daily_trends;
  $("chart-range").textContent = `Last ${data.period_days} days, ${days[0].date} to ${days[days.length - 1].date} (${data.timezone})`;
  $("chart-empty").hidden = s.total_logs > 0;
  $("chart-summary").textContent = s.total_logs === 0
    ? "No data to summarise yet."
    : `${s.total_logs} symptoms logged on ${days.filter((d) => d.log_count > 0).length} days. Average severity ${s.average_severity.toFixed(1)}, highest ${s.highest_severity}. Days without entries appear as gaps.`;

  const labels = days.map((d) => d.date.slice(5));
  const values = days.map((d) => d.average_severity); // null stays null -> gap
  if (state.chart) {
    state.chart.data.labels = labels;
    state.chart.data.datasets[0].data = values;
    state.chart.update();
    return;
  }
  state.chart = new Chart($("chart"), {
    type: "line",
    data: { labels, datasets: [{ label: "Average severity", data: values, borderColor: "#0f766e", backgroundColor: "#0f766e", spanGaps: false, tension: 0.2, pointRadius: 4 }] },
    options: {
      responsive: true, maintainAspectRatio: false,
      scales: {
        y: { min: 1, max: 10, ticks: { stepSize: 1 }, title: { display: true, text: "Average severity (1–10)" } },
        x: { title: { display: true, text: "Date (UTC, MM-DD)" }, ticks: { maxTicksLimit: 10 } },
      },
      plugins: {
        legend: { display: false },
        tooltip: {
          callbacks: {
            title: (items) => state.trends.daily_trends[items[0].dataIndex].date + " (UTC)",
            label: (item) => `Average severity: ${item.parsed.y}`,
            afterLabel: (item) => `Symptoms logged: ${state.trends.daily_trends[item.dataIndex].log_count}`,
          },
        },
      },
    },
  });
}

/* ---------- loading (history and analytics fail independently) ---------- */
function showPanelError(messages) {
  const box = $("panel-error");
  box.replaceChildren();
  if (!messages.length) { box.hidden = true; return; }
  box.append(document.createTextNode(messages.join(" ") + " "));
  const retry = document.createElement("button");
  retry.type = "button"; retry.className = "btn-link"; retry.textContent = "Retry";
  retry.addEventListener("click", () => refresh());
  box.appendChild(retry);
  box.hidden = false;
}

async function refresh() {
$("export-btn").addEventListener("click", () => {
  window.location.href = `${base()}/export.xlsx`;
});  const problems = [];
  $("history-loading").hidden = false;
  const [history, trends] = await Promise.allSettled([loadHistory(), api(`${base()}/trends`)]);
  try {
    if (history.status === "rejected") throw history.reason;
    renderHistory(history.value);
  } catch (e) {
    $("history-loading").hidden = true;
    problems.push(`Could not load your symptom history. ${e.message}`);
  }
  try {
    if (trends.status === "rejected") throw trends.reason;
    renderTrends(trends.value);
  } catch (e) {
    problems.push(`Could not load the summary and chart. ${e.message}`);
  }
  showPanelError(problems);
  return problems.length === 0;
}

/* ---------- form ---------- */
function setStatus(text, ok) {
  const box = $("form-status");
  box.textContent = text;
  box.className = `notice ${ok ? "notice-ok" : "notice-error"}`;
  box.hidden = false;
}

function setFieldError(text) {
  $("description-error").textContent = text;
  $("description").setAttribute("aria-invalid", text ? "true" : "false");
}

function updateCounter() {
  const len = $("description").value.trim().length;
  $("description-count").textContent = `${len} / ${MAX_LEN}`;
  $("description-count").classList.toggle("over", len > MAX_LEN);
}

function updateSeverityOutput() {
  const v = Number($("severity").value);
  $("severity-output").textContent = `${v} · ${severityInfo(v).label}`;
}

async function onSubmit(event) {
  event.preventDefault();
  if (state.submitting) return; // guards against repeated clicks / Enter
  const description = $("description").value.trim();
  const severity = Number($("severity").value);
  setFieldError("");
  $("form-status").hidden = true;
  if (!description) return setFieldError("Describe your symptom before saving.");
  if (description.length > MAX_LEN) return setFieldError(`Keep it under ${MAX_LEN} characters.`);

  state.submitting = true;
  $("submit-btn").disabled = true;
  $("submit-btn").querySelector(".spinner").hidden = false;
  $("submit-label").textContent = "Saving…";
  let saved = false;
  try {
    const body = await api(base(), {
      method: "POST", // never auto-retried: the user decides
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ description, severity }),
    });
    if (!body || !body.data || typeof body.data.id !== "number") {
      throw Object.assign(new Error("Unexpected response. Check your history before trying again."), { kind: "invalid" });
    }
    saved = true;
    $("description").value = ""; updateCounter();
  } catch (e) {
    if (e.kind === "validation" && e.errors.length) setFieldError(e.errors.map((x) => x.message).join(" "));
    setStatus(e.message, false); // form values are preserved
  } finally {
    state.submitting = false;
    $("submit-btn").disabled = false;
    $("submit-btn").querySelector(".spinner").hidden = true;
    $("submit-label").textContent = "Save symptom";
  }
  if (saved) {
    // The insert succeeded; a refresh failure is reported separately and must not look like a failed save.
    setStatus("Symptom saved.", true);
    state.page = null; // jump to the newest page
    const ok = await refresh();
    if (!ok) setStatus("Symptom saved, but the dashboard could not refresh. Use Retry above.", true);
  }
}

$("symptom-form").addEventListener("submit", onSubmit);
$("description").addEventListener("input", updateCounter);
$("severity").addEventListener("input", updateSeverityOutput);
$("patient-select").addEventListener("change", (e) => {
  state.patient = e.target.value;
  state.page = null;
  $("form-status").hidden = true;
  refresh();
});
$("tz-select").addEventListener("change", (e) => {
  state.tz = e.target.value === "local" ? "local" : "utc";
  drawHistory(); // re-render from cached rows, no network call
});
$("prev-page").addEventListener("click", () => { if (state.page > 1) { state.page -= 1; refresh(); } });
$("next-page").addEventListener("click", () => { if (state.page < totalPages()) { state.page += 1; refresh(); } });
updateCounter();
updateSeverityOutput();
refresh();
