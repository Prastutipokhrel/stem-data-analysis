const DATA_PATH = "./data/institution_year_metrics_cleaned_latest.csv";
const DEFAULT_INSTITUTION = "Lamar University";

const seriesColors = ["#5b79a6", "#8a6b5a", "#a5a5a1", "#4f7f8c", "#6c9557", "#b07a42", "#7d6a91", "#9c6d7a", "#6e7f63", "#8c8c8a"];
const palette = {
  teal: "#557c91",
  emerald: "#4b8b4b",
  coral: "#b86d3a",
  gold: "#a58336",
  gray: "#9a9a97",
  blue: "#5b79a6",
};

const state = {
  rows: [],
  institutions: [],
  years: [],
  selectedInstitution: DEFAULT_INSTITUTION,
  selectedYear: null,
  selectedPeer: "",
  activeView: "overview",
  charts: {},
};

Chart.defaults.font.family = "Sora, sans-serif";
Chart.defaults.color = "#4e5760";
Chart.defaults.plugins.legend.labels.usePointStyle = true;
Chart.defaults.plugins.legend.labels.boxWidth = 12;
Chart.defaults.plugins.legend.labels.boxHeight = 12;
Chart.defaults.animation = false;

function toNumber(value) {
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : null;
}

function formatInt(value) {
  return value == null ? "N/A" : Math.round(value).toLocaleString();
}

function formatPct(value) {
  return value == null ? "N/A" : `${value.toFixed(1)}%`;
}

function pctChange(current, baseline) {
  if (current == null || baseline == null || baseline === 0) return null;
  return ((current - baseline) / baseline) * 100;
}

function ptsDiff(current, baseline) {
  if (current == null || baseline == null) return null;
  return current - baseline;
}

function fmtPts(value) {
  return value == null ? "N/A" : `${value >= 0 ? "+" : ""}${value.toFixed(1)} pts`;
}

function colorForInstitution(name) {
  let hash = 0;
  const text = String(name || "");
  for (let i = 0; i < text.length; i += 1) hash = (hash * 31 + text.charCodeAt(i)) >>> 0;
  return seriesColors[hash % seriesColors.length];
}

function chartOptions(extra = {}) {
  return {
    responsive: false,
    maintainAspectRatio: true,
    interaction: { mode: "index", intersect: false },
    plugins: {
      legend: { labels: { color: "#385069", padding: 12 } },
      tooltip: {
        backgroundColor: "rgba(250, 250, 248, 0.98)",
        borderColor: "rgba(96, 108, 120, 0.28)",
        borderWidth: 1,
        padding: 10,
        cornerRadius: 10,
        titleColor: "#2f3842",
        bodyColor: "#4d5966",
      },
    },
    scales: {
      x: { grid: { color: "rgba(96, 108, 120, 0.16)" }, ticks: { color: "#66707b" } },
      y: { grid: { color: "rgba(96, 108, 120, 0.16)" }, ticks: { color: "#66707b" } },
    },
    ...extra,
  };
}

function lockCanvasSize(canvas, height = 250) {
  if (!canvas) return;
  const parent = canvas.parentElement || canvas;
  const width = Math.max(320, Math.floor((parent.clientWidth || 900) - 8));
  canvas.width = width;
  canvas.height = height;
}

function replaceChart(key, canvasId, config, height = 250) {
  const canvas = document.getElementById(canvasId);
  if (!canvas) return null;
  lockCanvasSize(canvas, height);
  if (state.charts[key]) state.charts[key].destroy();
  state.charts[key] = new Chart(canvas, config);
  return state.charts[key];
}

function renderLegendListFromItems(listId, items) {
  const legend = document.getElementById(listId);
  if (!legend) return;
  legend.innerHTML = "";
  if (!items.length) {
    legend.innerHTML = '<li class="side-legend-item">No legend items</li>';
    return;
  }
  legend.innerHTML = items
    .map((item) => `<li class="side-legend-item"><span class="side-legend-swatch" style="background:${item.color}"></span><span>${item.label}</span></li>`)
    .join("");
}

function rowsForInstitution(name) {
  return state.rows.filter((row) => row.institution_name === name).sort((a, b) => a.year - b.year);
}

function rowForInstitutionYear(name, year) {
  return state.rows.find((row) => row.institution_name === name && row.year === year) || null;
}

function avg(values) {
  const valid = values.filter((value) => value != null);
  if (!valid.length) return null;
  return valid.reduce((sum, item) => sum + item, 0) / valid.length;
}

function setActiveView(view) {
  state.activeView = view;
  document.querySelectorAll(".view-tab").forEach((btn) => btn.classList.toggle("active", btn.dataset.view === view));
  document.querySelectorAll(".view-section").forEach((section) => section.classList.toggle("active", section.id === `view-${view}`));
}
function buildPeerOptions() {
  const peerSelect = document.getElementById("peerSelect");
  const peers = state.institutions.filter((name) => name !== state.selectedInstitution);
  if (!peers.includes(state.selectedPeer)) state.selectedPeer = peers[0] || "";
  peerSelect.innerHTML = peers.map((name) => `<option value="${name}">${name}</option>`).join("");
  peerSelect.value = state.selectedPeer;
}

function populateFilters() {
  const institutionSelect = document.getElementById("institutionSelect");
  const yearSelect = document.getElementById("yearSelect");
  const peerSelect = document.getElementById("peerSelect");

  institutionSelect.innerHTML = state.institutions.map((name) => `<option value="${name}">${name}</option>`).join("");
  yearSelect.innerHTML = state.years.map((year) => `<option value="${year}">${year}</option>`).join("");

  if (!state.institutions.includes(state.selectedInstitution)) state.selectedInstitution = state.institutions[0] || "";
  state.selectedYear = state.years[state.years.length - 1] || null;
  institutionSelect.value = state.selectedInstitution;
  yearSelect.value = String(state.selectedYear || "");

  buildPeerOptions();

  institutionSelect.addEventListener("change", () => {
    state.selectedInstitution = institutionSelect.value;
    buildPeerOptions();
    renderAll();
  });
  yearSelect.addEventListener("change", () => {
    state.selectedYear = Number(yearSelect.value);
    renderAll();
  });
  peerSelect.addEventListener("change", () => {
    state.selectedPeer = peerSelect.value;
    renderAll();
  });
}

function initViewTabs() {
  document.querySelectorAll(".view-tab").forEach((btn) => {
    btn.addEventListener("click", () => setActiveView(btn.dataset.view));
  });
}

function renderKpis() {
  const kpiGrid = document.getElementById("kpiGrid");
  const lamarRows = rowsForInstitution(DEFAULT_INSTITUTION);
  const row2024 = rowForInstitutionYear(DEFAULT_INSTITUTION, 2024);
  const prevEnrollmentRow = lamarRows.filter((row) => row.year < 2024 && row.stem_enrollment_total != null).slice(-1)[0];
  const prevCompletionRow = lamarRows.filter((row) => row.year < 2024 && row.stem_completions_total != null).slice(-1)[0];
  const prevRetentionRow = lamarRows.filter((row) => row.year < 2024 && row.full_time_retention != null).slice(-1)[0];
  const peerRows2024 = state.rows.filter((row) => row.year === 2024 && row.institution_name !== DEFAULT_INSTITUTION);

  const peerYieldAvg = avg(peerRows2024.map((row) => row.admissions_yield_rate));

  const enrollmentDelta = pctChange(row2024?.stem_enrollment_total ?? null, prevEnrollmentRow?.stem_enrollment_total ?? null);
  const completionDelta = row2024?.stem_completions_total != null && prevCompletionRow?.stem_completions_total != null
    ? row2024.stem_completions_total - prevCompletionRow.stem_completions_total
    : null;
  const retentionGap = ptsDiff(row2024?.full_time_retention ?? null, prevRetentionRow?.full_time_retention ?? null);
  const yieldGap = ptsDiff(row2024?.admissions_yield_rate ?? null, peerYieldAvg);

  const kpis = [
    {
      tone: "red",
      label: "STEM Total Enrollment",
      value: formatInt(row2024?.stem_enrollment_total ?? null),
      trend: enrollmentDelta == null ? "No prior-year enrollment baseline" : `${enrollmentDelta >= 0 ? "+" : ""}${enrollmentDelta.toFixed(1)}% vs ${prevEnrollmentRow.year}`,
      dir: enrollmentDelta != null && enrollmentDelta >= 0 ? "up" : "down",
    },
    {
      tone: "gold",
      label: "STEM Completions",
      value: formatInt(row2024?.stem_completions_total ?? null),
      trend: completionDelta == null ? "No prior-year completion baseline" : `${completionDelta >= 0 ? "+" : ""}${completionDelta.toFixed(0)} vs ${prevCompletionRow.year}`,
      dir: completionDelta != null && completionDelta >= 0 ? "up" : "down",
    },
    {
      tone: "green",
      label: "1st-Year Retention",
      value: formatPct(row2024?.full_time_retention ?? null),
      trend: retentionGap == null ? "No prior-year retention baseline" : `${fmtPts(retentionGap)} vs ${prevRetentionRow.year}`,
      dir: retentionGap != null && retentionGap >= 0 ? "up" : "down",
    },
    {
      tone: "blue",
      label: "Admission Yield Rate",
      value: formatPct(row2024?.admissions_yield_rate ?? null),
      trend: yieldGap == null ? "Peer yield benchmark unavailable" : `${fmtPts(yieldGap)} vs peer avg ${peerYieldAvg.toFixed(1)}%`,
      dir: yieldGap != null && yieldGap >= 0 ? "up" : "down",
    },
  ];

  kpiGrid.innerHTML = kpis.map((kpi) => `
    <article class="kpi-card tone-${kpi.tone}">
      <p class="kpi-label">${kpi.label}</p>
      <p class="kpi-value">${kpi.value}</p>
      <p class="kpi-trend ${kpi.dir}">${kpi.trend}</p>
    </article>`).join("");
}

function renderEnrollmentTrend() {
  const years = [...state.years];
  const datasets = state.institutions.map((institution) => {
    const byYear = new Map(rowsForInstitution(institution).map((row) => [row.year, row]));
    return {
      label: institution,
      data: years.map((year) => byYear.get(year)?.stem_enrollment_total ?? null),
      borderColor: colorForInstitution(institution),
      pointBackgroundColor: colorForInstitution(institution),
      pointRadius: 2,
      borderWidth: 2.2,
      tension: 0.23,
    };
  });

  replaceChart("enrollmentTrend", "enrollmentTrend", {
    type: "line",
    data: { labels: years, datasets },
    options: chartOptions({ scales: { y: { title: { display: true, text: "STEM enrollment total" } } } }),
  });
}

function renderGenderCompletionTrend() {
  const rows = rowsForInstitution(state.selectedInstitution).filter(
    (row) =>
      row.stem_completions_men != null ||
      row.stem_completions_women != null ||
      (row.completers_150_count != null && row.women_completer_share != null)
  );
  const labels = rows.map((row) => row.year);
  const women = rows.map((row) => {
    if (row.stem_completions_women != null) return row.stem_completions_women;
    if (row.completers_150_count != null && row.women_completer_share != null) {
      return (row.completers_150_count * row.women_completer_share) / 100.0;
    }
    return null;
  });
  const men = rows.map((row, idx) => {
    if (row.stem_completions_men != null) return row.stem_completions_men;
    if (row.completers_150_count != null && women[idx] != null) {
      return row.completers_150_count - women[idx];
    }
    return null;
  });

  document.getElementById("genderSubtitle").textContent = `${state.selectedInstitution} trend`;

  replaceChart("overviewGenderCompletion", "overviewGenderCompletion", {
    type: "line",
    data: {
      labels,
      datasets: [
        { label: "Men", data: men, borderColor: palette.blue, tension: 0.25, borderWidth: 2.2, pointRadius: 2 },
        { label: "Women", data: women, borderColor: palette.gold, tension: 0.25, borderWidth: 2.2, pointRadius: 2 },
      ],
    },
    options: chartOptions({ scales: { y: { title: { display: true, text: "Completers" } } } }),
  });
}

function pipelinePercent(numerator, denominator) {
  if (numerator == null || denominator == null || denominator === 0) return null;
  return (numerator / denominator) * 100;
}

function renderPipelineSteps() {
  const row = rowForInstitutionYear(DEFAULT_INSTITUTION, state.selectedYear);
  const stepsEl = document.getElementById("pipelineSteps");
  const titleEl = document.getElementById("pipelineTitle");
  const highlightEl = document.getElementById("pipelineHighlight");
  titleEl.textContent = `${state.selectedYear} Student Pipeline - ${DEFAULT_INSTITUTION}`;
  if (!row) {
    stepsEl.innerHTML = "";
    highlightEl.className = "finding-card tone-info";
    highlightEl.innerHTML = "<h4>Pipeline Context</h4><p>No pipeline data for selected year.</p>";
    return;
  }

  const gradTotal = (row.completers_150_count || 0) + (row.still_enrolled_count || 0) + (row.transfer_out_count || 0) + (row.no_longer_enrolled_count || 0);
  const steps = [
    { label: "Applicants", count: row.admissions_applicants, percent: 100, tone: "blue" },
    { label: "Admitted", count: row.admissions_admitted, percent: pipelinePercent(row.admissions_admitted, row.admissions_applicants), tone: "gold" },
    { label: "Enrolled", count: row.admissions_enrolled, percent: pipelinePercent(row.admissions_enrolled, row.admissions_applicants), tone: "orange" },
    { label: "Completed (150%)", count: row.completers_150_count, percent: pipelinePercent(row.completers_150_count, gradTotal), tone: "green" },
    { label: "No Longer Enrolled", count: row.no_longer_enrolled_count, percent: pipelinePercent(row.no_longer_enrolled_count, gradTotal), tone: "red" },
  ];

  stepsEl.innerHTML = steps.map((step) => {
    const width = Math.max(0, Math.min(100, step.percent || 0));
    return `<div class="overview-funnel-step"><p class="overview-funnel-label">${step.label}</p><div class="overview-funnel-track"><div class="overview-funnel-fill tone-${step.tone}" style="width:${width.toFixed(1)}%"><span class="overview-funnel-value">${formatInt(step.count)}</span></div></div><p class="overview-funnel-percent">${step.percent == null ? "N/A" : `${step.percent.toFixed(1)}%`}</p></div>`;
  }).join("");

  const peerRows = state.rows.filter((item) => item.year === state.selectedYear && item.institution_name !== DEFAULT_INSTITUTION && item.admissions_yield_rate != null);
  const peerYieldAvg = avg(peerRows.map((item) => item.admissions_yield_rate));
  const gap = ptsDiff(row.admissions_yield_rate, peerYieldAvg);
  if (gap == null) {
    highlightEl.className = "finding-card tone-info";
    highlightEl.innerHTML = "<h4>Pipeline Context</h4><p>Insufficient peer benchmark data for yield rate.</p>";
  } else if (gap < 0) {
    highlightEl.className = "finding-card tone-warn";
    highlightEl.innerHTML = `<h4>Key Gap</h4><p>Yield is ${fmtPts(Math.abs(gap))} below peer average in ${state.selectedYear}.</p>`;
  } else {
    highlightEl.className = "finding-card tone-good";
    highlightEl.innerHTML = `<h4>Strength</h4><p>Yield is ${fmtPts(gap)} above peer average in ${state.selectedYear}.</p>`;
  }
}
function renderPeerRetentionRank() {
  const rows = state.rows.filter((row) => row.year === state.selectedYear && row.full_time_retention != null).sort((a, b) => b.full_time_retention - a.full_time_retention);
  const labels = rows.map((row) => row.institution_name);
  const values = rows.map((row) => row.full_time_retention);
  const colors = labels.map((label) => colorForInstitution(label));

  document.getElementById("retentionTitle").textContent = `Full-time Retention ${state.selectedYear}`;

  replaceChart("peerRetentionRank", "peerRetentionRank", {
    type: "bar",
    data: { labels, datasets: [{ label: "Full-time retention (%)", data: values, backgroundColor: colors, borderRadius: 6, maxBarThickness: 34 }] },
    options: chartOptions({ indexAxis: "y", plugins: { legend: { display: false } }, scales: { x: { beginAtZero: true, title: { display: true, text: "Retention (%)" } } } }),
  });

  renderLegendListFromItems("peerRetentionLegendList", labels.map((label, index) => ({ label, color: colors[index] })));
}

function renderFindings() {
  const rowsInst = rowsForInstitution(state.selectedInstitution);
  const rowYear = rowForInstitutionYear(state.selectedInstitution, state.selectedYear);
  const peerRows = state.rows.filter((row) => row.year === state.selectedYear && row.institution_name !== state.selectedInstitution);
  const peerRetentionAvg = avg(peerRows.map((row) => row.full_time_retention));
  const peerCompletionAvg = avg(peerRows.map((row) => row.completion_share_150));

  const firstEnroll = rowsInst.find((row) => row.stem_enrollment_total != null);
  const lastEnroll = [...rowsInst].reverse().find((row) => row.stem_enrollment_total != null);
  const enrollGrowth = firstEnroll && lastEnroll ? pctChange(lastEnroll.stem_enrollment_total, firstEnroll.stem_enrollment_total) : null;

  const findings = [
    rowYear && peerRetentionAvg != null
      ? {
          tone: rowYear.full_time_retention >= peerRetentionAvg ? "good" : "warn",
          title: "Retention Benchmark Gap",
          body: `${state.selectedInstitution} is ${fmtPts(Math.abs(rowYear.full_time_retention - peerRetentionAvg))} ${rowYear.full_time_retention >= peerRetentionAvg ? "above" : "below"} peer average in ${state.selectedYear}.`,
        }
      : null,
    rowYear && peerCompletionAvg != null
      ? {
          tone: rowYear.completion_share_150 >= peerCompletionAvg ? "info" : "warn",
          title: "Completion Position",
          body: `${state.selectedInstitution} completion share is ${fmtPts(Math.abs(rowYear.completion_share_150 - peerCompletionAvg))} ${rowYear.completion_share_150 >= peerCompletionAvg ? "above" : "below"} peer average.`,
        }
      : null,
    enrollGrowth != null
      ? {
          tone: enrollGrowth >= 0 ? "good" : "warn",
          title: "Long-Run Enrollment Trend",
          body: `STEM enrollment changed by ${enrollGrowth >= 0 ? "+" : ""}${enrollGrowth.toFixed(1)}% from ${firstEnroll.year} to ${lastEnroll.year}.`,
        }
      : null,
  ].filter(Boolean);

  const findingsList = document.getElementById("findingsList");
  findingsList.innerHTML = findings.length
    ? findings.map((finding) => `<div class="finding-card tone-${finding.tone}"><h4>${finding.title}</h4><p>${finding.body}</p></div>`).join("")
    : '<div class="finding-card tone-info"><h4>No findings available</h4><p>Add more complete data to generate benchmark findings.</p></div>';
}

function renderAdmissionsTrend() {
  const rows = rowsForInstitution(state.selectedInstitution).filter((row) => row.admissions_applicants != null);
  replaceChart("admissionsTrend", "admissionsTrend", {
    type: "line",
    data: {
      labels: rows.map((row) => row.year),
      datasets: [
        { label: "Applicants", data: rows.map((row) => row.admissions_applicants), borderColor: palette.teal, tension: 0.25, pointRadius: 2 },
        { label: "Admitted", data: rows.map((row) => row.admissions_admitted), borderColor: palette.emerald, tension: 0.25, pointRadius: 2 },
        { label: "Enrolled", data: rows.map((row) => row.admissions_enrolled), borderColor: palette.coral, tension: 0.25, pointRadius: 2 },
        { label: "Yield rate (%)", data: rows.map((row) => row.admissions_yield_rate), borderColor: palette.gold, yAxisID: "y1", tension: 0.25, pointRadius: 2 },
      ],
    },
    options: chartOptions({ scales: { y: { type: "linear", position: "left", title: { display: true, text: "Count" } }, y1: { type: "linear", position: "right", grid: { drawOnChartArea: false }, title: { display: true, text: "Yield (%)" } } } }),
  });
}

function renderCompletionPipelineTrend() {
  const rows = rowsForInstitution(state.selectedInstitution).filter((row) => row.completers_150_count != null);
  replaceChart("completionPipeline", "completionPipeline", {
    type: "bar",
    data: {
      labels: rows.map((row) => row.year),
      datasets: [
        { label: "Completers", data: rows.map((row) => row.completers_150_count || 0), backgroundColor: palette.teal },
        { label: "Transfer-out", data: rows.map((row) => row.transfer_out_count || 0), backgroundColor: palette.gold },
        { label: "Still enrolled", data: rows.map((row) => row.still_enrolled_count || 0), backgroundColor: palette.gray },
        { label: "No longer enrolled", data: rows.map((row) => row.no_longer_enrolled_count || 0), backgroundColor: palette.coral },
      ],
    },
    options: chartOptions({ scales: { x: { stacked: true }, y: { stacked: true, beginAtZero: true } } }),
  });
}

function renderGenderEquityTrend() {
  const rows = rowsForInstitution(state.selectedInstitution).filter((row) => row.stem_women_share != null || row.women_completer_share != null);
  replaceChart("genderEquityTrend", "genderEquityTrend", {
    type: "line",
    data: {
      labels: rows.map((row) => row.year),
      datasets: [
        { label: "Women share in STEM enrollment (%)", data: rows.map((row) => row.stem_women_share), borderColor: palette.coral, tension: 0.25, pointRadius: 2 },
        { label: "Women share among completers (%)", data: rows.map((row) => row.women_completer_share), borderColor: palette.teal, tension: 0.25, pointRadius: 2 },
      ],
    },
    options: chartOptions({ scales: { y: { title: { display: true, text: "Share (%)" } } } }),
  });
}

function renderAidTrend() {
  const rows = rowsForInstitution(state.selectedInstitution).filter((row) => row.aid_avg_grant != null);
  replaceChart("aidTrend", "aidTrend", {
    type: "line",
    data: {
      labels: rows.map((row) => row.year),
      datasets: [
        { label: "Average grant ($)", data: rows.map((row) => row.aid_avg_grant), borderColor: palette.teal, yAxisID: "y", tension: 0.25 },
        { label: "Loan recipients (%)", data: rows.map((row) => row.aid_loan_percent), borderColor: palette.coral, yAxisID: "y1", tension: 0.25 },
        { label: "Pell recipients (%)", data: rows.map((row) => row.aid_pell_percent), borderColor: palette.gold, yAxisID: "y1", tension: 0.25 },
      ],
    },
    options: chartOptions({ scales: { y: { type: "linear", position: "left", title: { display: true, text: "Grant ($)" } }, y1: { type: "linear", position: "right", grid: { drawOnChartArea: false }, title: { display: true, text: "Percent (%)" } } } }),
  });
}

function renderAidEffect() {
  const selectedRows = rowsForInstitution(state.selectedInstitution).filter((row) => row.aid_avg_grant != null && row.full_time_retention != null);
  const peers = state.rows.filter((row) => row.year === state.selectedYear && row.institution_name !== state.selectedInstitution && row.aid_avg_grant != null && row.full_time_retention != null);

  replaceChart("aidEffect", "aidEffect", {
    type: "scatter",
    data: {
      datasets: [
        { label: "Selected institution over time", data: selectedRows.map((row) => ({ x: row.aid_avg_grant, y: row.full_time_retention })), backgroundColor: palette.teal, pointRadius: 5 },
        { label: "Peer institutions in selected year", data: peers.map((row) => ({ x: row.aid_avg_grant, y: row.full_time_retention })), backgroundColor: palette.coral, pointRadius: 5 },
      ],
    },
    options: chartOptions({ interaction: { mode: "nearest", intersect: true }, scales: { x: { title: { display: true, text: "Average grant ($)" } }, y: { title: { display: true, text: "Full-time retention (%)" } } } }),
  });
}
function renderPeerTableAndCharts() {
  const rows = state.rows.filter((row) => row.year === state.selectedYear && row.completion_share_150 != null).sort((a, b) => b.completion_share_150 - a.completion_share_150);
  const avgCompletion = avg(rows.map((row) => row.completion_share_150));

  const body = document.getElementById("peerTableBody");
  body.innerHTML = rows.map((row, index) => {
    let statusLabel = "Average";
    let statusTone = "info";
    const diff = row.completion_share_150 - avgCompletion;
    if (diff >= 2) {
      statusLabel = "Above Avg";
      statusTone = "good";
    } else if (diff <= -2) {
      statusLabel = "Below Avg";
      statusTone = "warn";
    }
    return `<tr><td>${index + 1}</td><td>${row.institution_name}</td><td>${formatInt(row.stem_enrollment_total)}</td><td>${formatPct(row.admissions_yield_rate)}</td><td>${formatPct(row.full_time_retention)}</td><td>${formatPct(row.completion_share_150)}</td><td>${formatPct(row.stem_women_share)}</td><td><span class="status-pill tone-${statusTone}">${statusLabel}</span></td></tr>`;
  }).join("");

  replaceChart("peerCompletionRank", "peerCompletionRank", {
    type: "bar",
    data: {
      labels: rows.map((row) => row.institution_name),
      datasets: [{ label: "Completion share (%)", data: rows.map((row) => row.completion_share_150), backgroundColor: rows.map((row) => colorForInstitution(row.institution_name)), borderRadius: 6, maxBarThickness: 34 }],
    },
    options: chartOptions({ plugins: { legend: { display: false } }, scales: { y: { beginAtZero: true } } }),
  });
}

function renderRetentionCompare() {
  const selectedRows = rowsForInstitution(state.selectedInstitution);
  const peerRows = rowsForInstitution(state.selectedPeer);
  const peerByYear = new Map(peerRows.map((row) => [row.year, row]));

  const labels = selectedRows.map((row) => row.year).filter((year) => rowForInstitutionYear(state.selectedInstitution, year)?.full_time_retention != null && peerByYear.get(year)?.full_time_retention != null);

  replaceChart("retentionCompare", "retentionCompare", {
    type: "line",
    data: {
      labels,
      datasets: [
        { label: state.selectedInstitution, data: labels.map((year) => rowForInstitutionYear(state.selectedInstitution, year).full_time_retention), borderColor: palette.teal, tension: 0.25 },
        { label: state.selectedPeer, data: labels.map((year) => peerByYear.get(year).full_time_retention), borderColor: palette.coral, tension: 0.25 },
      ],
    },
    options: chartOptions({}),
  });

  document.getElementById("retentionCompareSub").textContent = `${state.selectedInstitution} vs ${state.selectedPeer}`;
}

function renderNotes() {
  const trendNotes = document.getElementById("trendNotes");
  const dataNotes = document.getElementById("dataNotes");

  const rows = rowsForInstitution(state.selectedInstitution);
  const first = rows.find((row) => row.full_time_retention != null);
  const last = [...rows].reverse().find((row) => row.full_time_retention != null);

  const notes = [];
  if (first && last) notes.push(`Full-time retention changed by ${(last.full_time_retention - first.full_time_retention).toFixed(1)} points from ${first.year} to ${last.year}.`);

  const enrollFirst = rows.find((row) => row.stem_enrollment_total != null);
  const enrollLast = [...rows].reverse().find((row) => row.stem_enrollment_total != null);
  if (enrollFirst && enrollLast) notes.push(`STEM enrollment changed by ${pctChange(enrollLast.stem_enrollment_total, enrollFirst.stem_enrollment_total).toFixed(1)}% between ${enrollFirst.year} and ${enrollLast.year}.`);

  trendNotes.innerHTML = (notes.length ? notes : ["No trend notes available."]).map((note) => `<li>${note}</li>`).join("");
  dataNotes.innerHTML = [
    "URM/race breakdown fields are not included in the current derived dataset.",
    "Gender completion trend uses direct STEM men/women completions when available.",
    "This static build is intended for public sharing on GitHub Pages.",
  ].map((note) => `<li>${note}</li>`).join("");
}

function renderAll() {
  renderKpis();
  renderEnrollmentTrend();
  renderGenderCompletionTrend();
  renderPipelineSteps();
  renderPeerRetentionRank();
  renderFindings();

  renderAdmissionsTrend();
  renderCompletionPipelineTrend();

  renderGenderEquityTrend();
  renderAidTrend();
  renderAidEffect();

  renderPeerTableAndCharts();
  renderRetentionCompare();
  renderNotes();
}

function normalizeRows(rawRows) {
  return rawRows
    .map((row) => ({
      source: row.source || null,
      unitid: toNumber(row.unitid),
      institution_name: row.institution_name || null,
      year: toNumber(row.year),
      full_time_retention: toNumber(row.full_time_retention),
      part_time_retention: toNumber(row.part_time_retention),
      completion_share_150: toNumber(row.completion_share_150),
      completers_150_count: toNumber(row.completers_150_count),
      transfer_out_count: toNumber(row.transfer_out_count),
      still_enrolled_count: toNumber(row.still_enrolled_count),
      no_longer_enrolled_count: toNumber(row.no_longer_enrolled_count),
      women_completer_share: toNumber(row.women_completer_share),
      stem_enrollment_total: toNumber(row.stem_enrollment_total),
      stem_women_share: toNumber(row.stem_women_share),
      admissions_applicants: toNumber(row.admissions_applicants),
      admissions_admitted: toNumber(row.admissions_admitted),
      admissions_enrolled: toNumber(row.admissions_enrolled),
      admissions_yield_rate: toNumber(row.admissions_yield_rate),
      aid_avg_grant: toNumber(row.aid_avg_grant),
      aid_loan_percent: toNumber(row.aid_loan_percent),
      aid_pell_percent: toNumber(row.aid_pell_percent),
      stem_completions_total: toNumber(row.stem_completions_total),
      stem_completions_men: toNumber(row.stem_completions_men),
      stem_completions_women: toNumber(row.stem_completions_women),
    }))
    .filter((row) => row.institution_name && row.year != null);
}

function bootstrap() {
  Papa.parse(DATA_PATH, {
    download: true,
    header: true,
    complete: (result) => {
      state.rows = normalizeRows(result.data || []);
      state.institutions = [...new Set(state.rows.map((row) => row.institution_name))].sort();
      state.years = [...new Set(state.rows.map((row) => row.year))].sort((a, b) => a - b);
      populateFilters();
      initViewTabs();
      setActiveView("overview");
      renderAll();
    },
    error: () => {
      alert("Failed to load dashboard data file. Ensure docs/data/institution_year_metrics_cleaned_latest.csv exists.");
    },
  });
}

bootstrap();
