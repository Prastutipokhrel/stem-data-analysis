function parseData(id) {
    const node = document.getElementById(id);
    return node ? JSON.parse(node.textContent) : null;
}

async function exportDashboardPdf() {
    const exportButton = document.getElementById("exportPdfBtn");
    const pageNode = document.querySelector("main.page");
    if (!pageNode || !exportButton) {
        return;
    }

    const buttonText = exportButton.textContent;
    exportButton.disabled = true;
    exportButton.textContent = "Building PDF...";
    document.body.classList.add("pdf-export-mode");

    try {
        if (!window.html2canvas || !window.jspdf?.jsPDF) {
            window.print();
            return;
        }

        const canvas = await window.html2canvas(pageNode, {
            scale: 2,
            useCORS: true,
            backgroundColor: "#f4f7fb",
            logging: false,
            windowWidth: document.documentElement.scrollWidth,
            windowHeight: document.documentElement.scrollHeight,
        });

        const { jsPDF } = window.jspdf;
        const pdf = new jsPDF({
            orientation: "landscape",
            unit: "pt",
            format: "a4",
        });

        const margin = 16;
        const pageWidth = pdf.internal.pageSize.getWidth();
        const pageHeight = pdf.internal.pageSize.getHeight();
        const printableWidth = pageWidth - margin * 2;
        const printableHeight = pageHeight - margin * 2;

        const imageWidth = printableWidth;
        const imageHeight = (canvas.height * imageWidth) / canvas.width;
        const imageData = canvas.toDataURL("image/png");

        let renderedHeight = 0;
        pdf.addImage(
            imageData,
            "PNG",
            margin,
            margin,
            imageWidth,
            imageHeight,
            undefined,
            "FAST"
        );
        renderedHeight += printableHeight;

        while (renderedHeight < imageHeight) {
            pdf.addPage("a4", "landscape");
            pdf.addImage(
                imageData,
                "PNG",
                margin,
                margin - renderedHeight,
                imageWidth,
                imageHeight,
                undefined,
                "FAST"
            );
            renderedHeight += printableHeight;
        }

        const stamp = new Date().toISOString().slice(0, 10);
        pdf.save(`stem_dashboard_${stamp}.pdf`);
    } catch (error) {
        console.error("PDF export failed:", error);
        window.print();
    } finally {
        document.body.classList.remove("pdf-export-mode");
        exportButton.disabled = false;
        exportButton.textContent = buttonText;
    }
}

function initPdfExport() {
    const exportButton = document.getElementById("exportPdfBtn");
    if (!exportButton) {
        return;
    }
    exportButton.addEventListener("click", () => {
        exportDashboardPdf();
    });
}

const palette = {
    teal: "#557c91",
    emerald: "#4b8b4b",
    coral: "#b86d3a",
    gold: "#a58336",
    slate: "#5e6570",
    gray: "#9a9a97",
};

const seriesColors = [
    "#5b79a6",
    "#8a6b5a",
    "#a5a5a1",
    "#4f7f8c",
    "#6c9557",
    "#b07a42",
    "#7d6a91",
    "#9c6d7a",
    "#6e7f63",
    "#8c8c8a",
];

Chart.defaults.font.family = "Sora, sans-serif";
Chart.defaults.color = "#4e5760";
Chart.defaults.plugins.legend.labels.usePointStyle = true;
Chart.defaults.plugins.legend.labels.boxWidth = 12;
Chart.defaults.plugins.legend.labels.boxHeight = 12;
Chart.defaults.plugins.legend.position = "bottom";
Chart.defaults.maintainAspectRatio = true;
Chart.defaults.animation = false;
Chart.defaults.transitions.active.animation.duration = 0;
Chart.defaults.transitions.resize.animation.duration = 0;
initPdfExport();

function lockCanvasSize(canvas, height = 280) {
    if (!canvas || !canvas.parentElement) {
        return;
    }
    const parentWidth = Math.max(320, Math.floor(canvas.parentElement.clientWidth - 8));
    canvas.width = parentWidth;
    canvas.height = height;
}

function withBaseOptions(options = {}) {
    return {
        responsive: false,
        interaction: { mode: "index", intersect: false },
        plugins: {
            tooltip: {
                backgroundColor: "rgba(250, 250, 248, 0.98)",
                borderColor: "rgba(96, 108, 120, 0.28)",
                borderWidth: 1,
                padding: 10,
                cornerRadius: 10,
                titleColor: "#2f3842",
                bodyColor: "#4d5966",
            },
            legend: {
                labels: {
                    color: "#4d5966",
                    padding: 14,
                },
            },
        },
        scales: {
            x: {
                grid: { color: "rgba(96, 108, 120, 0.16)" },
                ticks: { color: "#66707b" },
            },
            y: {
                grid: { color: "rgba(96, 108, 120, 0.16)" },
                ticks: { color: "#66707b" },
                beginAtZero: false,
            },
        },
        ...options,
    };
}

function createLineChart(canvasId, labels, datasets, options = {}, canvasHeight = 280) {
    const canvas = document.getElementById(canvasId);
    if (!canvas || !labels || labels.length === 0) {
        return null;
    }
    lockCanvasSize(canvas, canvasHeight);

    const enhancedDatasets = datasets.map((dataset) => ({
        pointRadius: 2,
        pointHoverRadius: 4,
        borderWidth: 2.3,
        ...dataset,
    }));

    return new Chart(canvas, {
        type: "line",
        data: { labels, datasets: enhancedDatasets },
        options: withBaseOptions({
            animation: false,
            ...options,
        }),
    });
}

function createBarChart(canvasId, labels, datasets, options = {}, canvasHeight = 280) {
    const canvas = document.getElementById(canvasId);
    if (!canvas || !labels || labels.length === 0) {
        return null;
    }
    lockCanvasSize(canvas, canvasHeight);

    const enhancedDatasets = datasets.map((dataset) => ({
        borderRadius: 6,
        maxBarThickness: 34,
        ...dataset,
    }));

    return new Chart(canvas, {
        type: "bar",
        data: { labels, datasets: enhancedDatasets },
        options: withBaseOptions({
            interaction: { mode: "nearest", intersect: true },
            animation: false,
            ...options,
        }),
    });
}

function colorForInstitution(name) {
    const text = `${name || ""}`;
    let hash = 0;
    for (let i = 0; i < text.length; i += 1) {
        hash = (hash * 31 + text.charCodeAt(i)) >>> 0;
    }
    return seriesColors[hash % seriesColors.length];
}

function renderEnrollmentLegend(chart) {
    renderLegendListFromDatasets("enrollmentLegendList", chart);
}

function renderLegendListFromDatasets(listId, chart) {
    const legendList = document.getElementById(listId);
    if (!legendList) {
        return;
    }
    legendList.innerHTML = "";
    if (!chart?.data?.datasets?.length) {
        const emptyItem = document.createElement("li");
        emptyItem.className = "side-legend-item";
        emptyItem.textContent = "No institutions selected";
        legendList.appendChild(emptyItem);
        return;
    }
    chart.data.datasets.forEach((dataset) => {
        const item = document.createElement("li");
        item.className = "side-legend-item";

        const swatch = document.createElement("span");
        swatch.className = "side-legend-swatch";
        swatch.style.backgroundColor = dataset.borderColor || "#4f6570";

        const name = document.createElement("span");
        name.textContent = dataset.label || "Institution";

        item.appendChild(swatch);
        item.appendChild(name);
        legendList.appendChild(item);
    });
}

function renderLegendListFromItems(listId, items) {
    const legendList = document.getElementById(listId);
    if (!legendList) {
        return;
    }
    legendList.innerHTML = "";
    if (!items?.length) {
        const emptyItem = document.createElement("li");
        emptyItem.className = "side-legend-item";
        emptyItem.textContent = "No legend items";
        legendList.appendChild(emptyItem);
        return;
    }
    items.forEach((entry) => {
        const item = document.createElement("li");
        item.className = "side-legend-item";
        const swatch = document.createElement("span");
        swatch.className = "side-legend-swatch";
        swatch.style.backgroundColor = entry.color || "#4f6570";
        const name = document.createElement("span");
        name.textContent = entry.label || "Institution";
        item.appendChild(swatch);
        item.appendChild(name);
        legendList.appendChild(item);
    });
}

function initSideInstitutionFilter() {
    const form = document.getElementById("enrollmentFilterForm");
    if (!form) {
        return;
    }
    const dropdown = form.querySelector("[data-side-dropdown]");
    const toggle = form.querySelector("[data-side-toggle]");
    const menu = form.querySelector("[data-side-menu]");
    const labelNode = form.querySelector("[data-side-label]");
    const allCheckbox = form.querySelector("[data-side-all]");
    const itemCheckboxes = Array.from(form.querySelectorAll("[data-side-item]"));

    const selectedNames = () =>
        itemCheckboxes
            .filter((item) => item.checked)
            .map((item) => item.value);

    const syncSummaryLabel = () => {
        if (!labelNode) {
            return;
        }
        if (allCheckbox?.checked) {
            labelNode.textContent = "(All)";
            return;
        }
        const names = selectedNames();
        if (names.length === 0) {
            labelNode.textContent = "None selected";
            return;
        }
        if (names.length <= 2) {
            labelNode.textContent = names.join(", ");
            return;
        }
        labelNode.textContent = `${names[0]}, ${names[1]} +${names.length - 2} more`;
    };

    const syncAllFromItems = () => {
        if (!allCheckbox || itemCheckboxes.length === 0) {
            syncSummaryLabel();
            return;
        }
        allCheckbox.checked = itemCheckboxes.every((item) => item.checked);
        syncSummaryLabel();
    };

    const syncItemsFromAll = () => {
        if (!allCheckbox) {
            return;
        }
        itemCheckboxes.forEach((item) => {
            item.checked = allCheckbox.checked;
        });
        syncSummaryLabel();
    };

    const closeMenu = () => {
        if (!menu || !toggle) {
            return;
        }
        menu.hidden = true;
        toggle.setAttribute("aria-expanded", "false");
    };

    const openMenu = () => {
        if (!menu || !toggle) {
            return;
        }
        menu.hidden = false;
        toggle.setAttribute("aria-expanded", "true");
    };

    toggle?.addEventListener("click", () => {
        if (!menu) {
            return;
        }
        if (menu.hidden) {
            openMenu();
            return;
        }
        closeMenu();
    });

    document.addEventListener("click", (event) => {
        if (!dropdown || dropdown.contains(event.target)) {
            return;
        }
        closeMenu();
    });
    document.addEventListener("keydown", (event) => {
        if (event.key === "Escape") {
            closeMenu();
        }
    });

    allCheckbox?.addEventListener("change", syncItemsFromAll);
    itemCheckboxes.forEach((item) => item.addEventListener("change", syncAllFromItems));

    form.addEventListener("submit", () => {
        const hasSelection = itemCheckboxes.some((item) => item.checked);
        if (!hasSelection && allCheckbox) {
            allCheckbox.checked = true;
            syncItemsFromAll();
        }
    });

    syncAllFromItems();
}

initSideInstitutionFilter();

const retention = parseData("chart-retention");
createLineChart(
    "retentionTrend",
    retention?.labels,
    [
        {
            label: "Full-time retention",
            data: retention?.full_time,
            borderColor: palette.teal,
            backgroundColor: "rgba(15,109,115,0.15)",
            tension: 0.28,
        },
        {
            label: "Part-time retention",
            data: retention?.part_time,
            borderColor: palette.coral,
            backgroundColor: "rgba(212,87,63,0.14)",
            tension: 0.28,
        },
    ],
    {
        scales: {
            y: {
                title: { display: true, text: "Retention (%)" },
            },
        },
    }
);

const enrollment = parseData("chart-enrollment");
const enrollmentSideLegend = document.getElementById("enrollmentLegendList");
const enrollmentChart = createLineChart(
    "enrollmentTrend",
    enrollment?.labels,
    (enrollment?.series || []).map((series) => ({
        label: series.label,
        data: series.data,
        borderColor: colorForInstitution(series.label),
        pointBackgroundColor: colorForInstitution(series.label),
        backgroundColor: "transparent",
        tension: 0.23,
    })),
    {
        plugins: {
            legend: {
                display: !enrollmentSideLegend,
            },
        },
        scales: {
            y: { title: { display: true, text: "STEM enrollment total" } },
        },
    },
    330
);
renderEnrollmentLegend(enrollmentChart);

const lamarEnrollmentMix = parseData("chart-lamar-enrollment-mix");
createBarChart(
    "lamarEnrollmentMix",
    lamarEnrollmentMix?.labels,
    [
        {
            label: "Full-time enrollment",
            data: lamarEnrollmentMix?.full_time,
            backgroundColor: palette.teal,
        },
        {
            label: "Part-time enrollment",
            data: lamarEnrollmentMix?.part_time,
            backgroundColor: palette.gold,
        },
    ],
    {
        scales: {
            y: {
                title: { display: true, text: "Students" },
                beginAtZero: true,
            },
        },
    }
);

const genderEnrollmentGap = parseData("chart-gender-enrollment-gap");
createLineChart(
    "enrollmentGenderGap",
    genderEnrollmentGap?.labels,
    [
        {
            label: "Men enrolled",
            data: genderEnrollmentGap?.men,
            borderColor: "#4f76a3",
            pointBackgroundColor: "#4f76a3",
            backgroundColor: "rgba(79,118,163,0.12)",
            tension: 0.24,
        },
        {
            label: "Women enrolled",
            data: genderEnrollmentGap?.women,
            borderColor: "#b08a3b",
            pointBackgroundColor: "#b08a3b",
            backgroundColor: "rgba(176,138,59,0.12)",
            tension: 0.24,
        },
    ],
    {
        scales: {
            y: { title: { display: true, text: "Students" } },
        },
    }
);

const enrollment2024Compare = parseData("chart-enrollment-2024-compare");
const enrollment2024Colors = (enrollment2024Compare?.labels || []).map((label) =>
    colorForInstitution(label)
);
createBarChart(
    "enrollment2024Comparison",
    enrollment2024Compare?.labels,
    [
        {
            label: "STEM enrollment (2024)",
            data: enrollment2024Compare?.values,
            backgroundColor: enrollment2024Colors,
            borderColor: enrollment2024Colors,
        },
    ],
    {
        plugins: {
            legend: { display: false },
        },
        scales: {
            y: {
                title: { display: true, text: "Students" },
                beginAtZero: true,
            },
        },
    }
);

const overviewCompletion = parseData("chart-overview-completion");
const overviewCompletionChart = createLineChart(
    "overviewCompletionTrend",
    overviewCompletion?.labels,
    (overviewCompletion?.series || []).map((series) => ({
        label: series.label,
        data: series.data,
        borderColor: colorForInstitution(series.label),
        pointBackgroundColor: colorForInstitution(series.label),
        backgroundColor: "transparent",
        tension: 0.24,
    })),
    {
        plugins: {
            legend: {
                display: false,
            },
        },
        scales: {
            y: { title: { display: true, text: "Completions" } },
        },
    },
    250
);
renderLegendListFromDatasets("overviewCompletionLegendList", overviewCompletionChart);

const completionPipeline = parseData("chart-completion-pipeline");
createBarChart(
    "completionPipeline",
    completionPipeline?.labels,
    [
        {
            label: "Completers",
            data: completionPipeline?.completers,
            backgroundColor: palette.teal,
        },
        {
            label: "Transfer-out",
            data: completionPipeline?.transfer_out,
            backgroundColor: palette.gold,
        },
        {
            label: "Still enrolled",
            data: completionPipeline?.still_enrolled,
            backgroundColor: palette.gray,
        },
        {
            label: "No longer enrolled",
            data: completionPipeline?.no_longer_enrolled,
            backgroundColor: palette.coral,
        },
    ],
    {
        scales: {
            x: { stacked: true },
            y: { stacked: true, beginAtZero: true },
        },
    }
);

const aidTrend = parseData("chart-aid-trend");
createLineChart(
    "aidTrend",
    aidTrend?.labels,
    [
        {
            label: "Average grant ($)",
            data: aidTrend?.avg_grant,
            borderColor: palette.teal,
            yAxisID: "y",
            tension: 0.25,
        },
        {
            label: "Loan recipients (%)",
            data: aidTrend?.loan_percent,
            borderColor: palette.coral,
            yAxisID: "y1",
            tension: 0.25,
        },
        {
            label: "Pell recipients (%)",
            data: aidTrend?.pell_percent,
            borderColor: palette.gold,
            yAxisID: "y1",
            tension: 0.25,
        },
    ],
    {
        scales: {
            y: { type: "linear", position: "left", title: { display: true, text: "Grant ($)" } },
            y1: {
                type: "linear",
                position: "right",
                grid: { drawOnChartArea: false },
                title: { display: true, text: "Percent (%)" },
            },
        },
    }
);

const admissions = parseData("chart-admissions");
createLineChart(
    "admissionsTrend",
    admissions?.labels,
    [
        {
            label: "Applicants",
            data: admissions?.applicants,
            borderColor: palette.teal,
            yAxisID: "y",
            tension: 0.25,
        },
        {
            label: "Admissions",
            data: admissions?.admissions,
            borderColor: palette.emerald,
            yAxisID: "y",
            tension: 0.25,
        },
        {
            label: "Enrolled",
            data: admissions?.enrolled,
            borderColor: palette.coral,
            yAxisID: "y",
            tension: 0.25,
        },
        {
            label: "Yield rate (%)",
            data: admissions?.yield_rate,
            borderColor: palette.gold,
            yAxisID: "y1",
            tension: 0.25,
        },
    ],
    {
        scales: {
            y: { type: "linear", position: "left", title: { display: true, text: "Count" } },
            y1: {
                type: "linear",
                position: "right",
                grid: { drawOnChartArea: false },
                title: { display: true, text: "Yield (%)" },
            },
        },
    }
);

const pipelineFunnel = parseData("chart-pipeline-funnel");
createBarChart(
    "pipelineFunnel",
    pipelineFunnel?.labels,
    [
        {
            label: "Selected institution",
            data: pipelineFunnel?.selected,
            backgroundColor: palette.teal,
        },
        {
            label: "Peer average",
            data: pipelineFunnel?.peer_avg,
            backgroundColor: palette.coral,
        },
    ],
    {
        scales: {
            y: { beginAtZero: true },
        },
    }
);

const aidEffect = parseData("chart-aid-effect");
const aidEffectCanvas = document.getElementById("aidEffect");
if (aidEffectCanvas) {
    lockCanvasSize(aidEffectCanvas);
    new Chart(aidEffectCanvas, {
        type: "scatter",
        data: {
            datasets: [
                {
                    label: "Selected institution over time",
                    data: aidEffect?.selected || [],
                    backgroundColor: palette.teal,
                    pointRadius: 5,
                },
                {
                    label: "Peer institutions in selected year",
                    data: aidEffect?.peers || [],
                    backgroundColor: palette.coral,
                    pointRadius: 5,
                },
            ],
        },
        options: withBaseOptions({
            interaction: { mode: "nearest", intersect: true },
            scales: {
                x: { title: { display: true, text: "Average grant ($)" } },
                y: { title: { display: true, text: "Full-time retention (%)" } },
            },
        }),
    });
}

const peerRetentionRank = parseData("chart-peer-ft-rank");
const peerRetentionColors = (peerRetentionRank?.labels || []).map((label) =>
    colorForInstitution(label)
);
createBarChart(
    "peerRetentionRank",
    peerRetentionRank?.labels,
    [
        {
            label: "Full-time retention (%)",
            data: peerRetentionRank?.values,
            backgroundColor: peerRetentionColors,
            borderColor: peerRetentionColors,
        },
    ],
    {
        plugins: {
            legend: {
                display: false,
            },
        },
        scales: {
            x: {
                ticks: { display: false },
                grid: { display: false },
            },
            y: {
                grid: { color: "rgba(47, 77, 108, 0.11)" },
                ticks: { color: "#5f728a" },
                beginAtZero: false,
            },
        },
    },
    220
);
renderLegendListFromItems(
    "peerRetentionLegendList",
    (peerRetentionRank?.labels || []).map((label, index) => ({
        label,
        color: peerRetentionColors[index],
    }))
);

const peerCompletionRank = parseData("chart-peer-completion-rank");
createBarChart(
    "peerCompletionRank",
    peerCompletionRank?.labels,
    [
        {
            label: "Completion share (%)",
            data: peerCompletionRank?.values,
            backgroundColor: palette.coral,
        },
    ]
);

const stemCompletion = parseData("chart-stem-completion");
createLineChart(
    "stemCompletionTrend",
    stemCompletion?.labels,
    [
        {
            label: "STEM bachelor's completions",
            data: stemCompletion?.values,
            borderColor: palette.emerald,
            tension: 0.25,
        },
    ]
);

const genderEquity = parseData("chart-gender-equity");
createLineChart(
    "genderEquityTrend",
    genderEquity?.labels,
    [
        {
            label: "Women share in STEM enrollment (%)",
            data: genderEquity?.women_share_enrollment,
            borderColor: palette.coral,
            tension: 0.25,
        },
        {
            label: "Women share among completers (%)",
            data: genderEquity?.women_share_completers,
            borderColor: palette.teal,
            tension: 0.25,
        },
    ],
    {
        scales: {
            y: { title: { display: true, text: "Share (%)" } },
        },
    }
);

const overviewGenderCompletion = parseData("chart-overview-gender-completion");
createLineChart(
    "overviewGenderCompletion",
    overviewGenderCompletion?.labels,
    [
        {
            label: "Men",
            data: overviewGenderCompletion?.men,
            borderColor: "#2f6ea5",
            pointBackgroundColor: "#2f6ea5",
            backgroundColor: "rgba(47,110,165,0.14)",
            tension: 0.23,
        },
        {
            label: "Women",
            data: overviewGenderCompletion?.women,
            borderColor: "#c8911f",
            pointBackgroundColor: "#c8911f",
            backgroundColor: "rgba(200,145,31,0.14)",
            tension: 0.23,
        },
    ],
    {
        scales: {
            y: { title: { display: true, text: "Completers" } },
        },
    },
    220
);

const retentionCompare = parseData("chart-retention-compare");
createLineChart(
    "retentionCompare",
    retentionCompare?.labels,
    [
        {
            label: "Selected institution",
            data: retentionCompare?.selected,
            borderColor: palette.teal,
            tension: 0.25,
        },
        {
            label: "Selected peer",
            data: retentionCompare?.peer,
            borderColor: palette.coral,
            tension: 0.25,
        },
    ]
);

const completionCompare = parseData("chart-completion-compare");
createLineChart(
    "completionCompare",
    completionCompare?.labels,
    [
        {
            label: "Selected institution",
            data: completionCompare?.selected,
            borderColor: palette.teal,
            tension: 0.25,
        },
        {
            label: "Selected peer",
            data: completionCompare?.peer,
            borderColor: palette.coral,
            tension: 0.25,
        },
    ]
);
