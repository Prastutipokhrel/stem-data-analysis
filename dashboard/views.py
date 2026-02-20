from __future__ import annotations

from datetime import datetime
from urllib.parse import urlencode

from django.http import HttpResponse
from django.shortcuts import render
from django.urls import reverse

from .services import DEFAULT_INSTITUTION, build_dashboard_context

VIEW_OPTIONS = (
    ("overview", "Overview"),
    ("enrollment", "Enrollment"),
    ("retention", "Retention"),
    ("equity", "Equity & Aid"),
    ("peers", "Peer Benchmarks"),
    ("notes", "Notes"),
)


def _safe_view(value: str | None) -> str:
    if value == "pipeline":
        return "enrollment"
    allowed = {item[0] for item in VIEW_OPTIONS}
    return value if value in allowed else "overview"


def _make_pdf_bytes(lines: list[str]) -> bytes:
    def escape(text: str) -> str:
        return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    # Keep it to a single printable page for a concise exported brief.
    max_lines = 58
    clipped = lines[:max_lines]
    if len(lines) > max_lines:
        clipped[-1] = "... (truncated)"

    commands = ["BT", "/F1 10 Tf", "50 790 Td", "14 TL"]
    for raw_line in clipped:
        line = (raw_line or "").strip()
        safe_line = escape(line[:140])
        commands.append(f"({safe_line}) Tj")
        commands.append("T*")
    commands.append("ET")
    stream = "\n".join(commands).encode("latin-1", errors="replace")

    objects: list[bytes] = []
    objects.append(b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n")
    objects.append(b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n")
    objects.append(
        b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >> endobj\n"
    )
    objects.append(b"4 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n")
    objects.append(
        f"5 0 obj << /Length {len(stream)} >> stream\n".encode("latin-1")
        + stream
        + b"\nendstream endobj\n"
    )

    result = bytearray()
    result.extend(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objects:
        offsets.append(len(result))
        result.extend(obj)

    xref_start = len(result)
    result.extend(f"xref\n0 {len(objects) + 1}\n".encode("latin-1"))
    result.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        result.extend(f"{offset:010d} 00000 n \n".encode("latin-1"))
    result.extend(
        (
            f"trailer << /Size {len(objects) + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref_start}\n%%EOF\n"
        ).encode("latin-1")
    )
    return bytes(result)


def _with_nav_context(context: dict, active_view: str) -> dict:
    base_params = {
        "institution": context.get("selected_institution_filter"),
        "year": context.get("selected_year_filter"),
        "peer": context.get("selected_peer_filter"),
        "institutions": context.get("selected_institutions") or [],
    }
    tabs = []
    for value, label in VIEW_OPTIONS:
        params = dict(base_params)
        params["view"] = value
        tabs.append(
            {
                "value": value,
                "label": label,
                "active": value == active_view,
                "url": f"?{urlencode(params, doseq=True)}",
            }
        )

    pdf_params = dict(base_params)
    pdf_params["view"] = active_view
    context["active_view"] = active_view
    context["view_tabs"] = tabs
    context["pdf_download_url"] = f"{reverse('dashboard-report-pdf')}?{urlencode(pdf_params, doseq=True)}"
    return context


def index(request):
    active_view = _safe_view(request.GET.get("view"))
    try:
        selected_institutions = (
            request.GET.getlist("institutions")
            if "institutions" in request.GET
            else None
        )
        context = build_dashboard_context(
            institution=request.GET.get("institution", DEFAULT_INSTITUTION),
            selected_institutions=selected_institutions,
            peer_institution=request.GET.get("peer"),
            selected_year=request.GET.get("year"),
        )
    except FileNotFoundError as exc:
        context = {
            "institutions": [],
            "selected_institution": DEFAULT_INSTITUTION,
            "selected_institution_filter": DEFAULT_INSTITUTION,
            "selected_institutions": [DEFAULT_INSTITUTION],
            "selected_institutions_is_all": False,
            "selected_institutions_display": DEFAULT_INSTITUTION,
            "all_institutions_value": "__all_institutions__",
            "all_institutions_label": "(All)",
            "selected_year": None,
            "selected_year_filter": "__all__",
            "selected_year_display": "All Years",
            "selected_year_is_all": True,
            "all_years_value": "__all__",
            "selected_peer": "",
            "selected_peer_filter": "__all_peers__",
            "selected_peer_display": "All Institutions (Peer Avg)",
            "selected_peer_is_all": True,
            "all_peers_value": "__all_peers__",
            "all_peers_label": "All Institutions (Peer Avg)",
            "available_years": [],
            "year_for_rank": None,
            "retention_rank_year": None,
            "kpi_cards": [],
            "retention_kpi_cards": [],
            "has_kpis": False,
            "funnel_highlight": {"tone": "info", "title": "Data", "message": "No funnel highlight available."},
            "retention_deep_dive_note": "No retention deep-dive note available.",
            "finding_cards": [],
            "peer_benchmark_rows": [],
            "insights": [],
            "data_issues": [f"Data file missing: {exc}"],
            "show_charts": {
                "retention": False,
                "enrollment": False,
                "enrollment_mix": False,
                "enrollment_gap": False,
                "enrollment_2024_compare": False,
                "retention_deep_dive": False,
                "retention_rank_2024": False,
                "completion_pipeline": False,
                "pipeline_funnel": False,
                "admissions": False,
                "aid_trend": False,
                "overview_completion": False,
                "overview_gender_completion": False,
                "aid_effect": False,
                "stem_completion": False,
                "gender_equity": False,
                "peer_ft_rank": False,
                "peer_completion_rank": False,
                "retention_compare": False,
                "completion_compare": False,
            },
            "correlations": {},
            "chart_retention": {"labels": [], "full_time": [], "part_time": []},
            "chart_completion_pipeline": {"labels": [], "completers": [], "transfer_out": [], "still_enrolled": [], "no_longer_enrolled": []},
            "chart_aid_trend": {"labels": [], "avg_grant": [], "loan_percent": [], "pell_percent": []},
            "chart_admissions": {"labels": [], "applicants": [], "admissions": [], "enrolled": [], "yield_rate": []},
            "chart_enrollment": {"labels": [], "series": []},
            "chart_lamar_enrollment_mix": {"labels": [], "full_time": [], "part_time": []},
            "chart_gender_enrollment_gap": {"labels": [], "men": [], "women": []},
            "chart_enrollment_2024_compare": {"labels": [], "values": []},
            "chart_retention_deep_dive": {"labels": [], "values": []},
            "chart_retention_rank_2024": {"labels": [], "values": []},
            "chart_stem_completion": {"labels": [], "values": []},
            "chart_overview_completion": {"labels": [], "series": []},
            "chart_gender_equity": {"labels": [], "women_share_enrollment": [], "women_share_completers": []},
            "chart_overview_gender_completion": {"labels": [], "men": [], "women": []},
            "chart_pipeline_funnel": {"labels": [], "selected": [], "peer_avg": []},
            "overview_pipeline_year": 2024,
            "overview_pipeline_steps": [],
            "chart_peer_ft_rank": {"labels": [], "values": []},
            "chart_peer_completion_rank": {"labels": [], "values": []},
            "chart_aid_effect": {"selected": [], "peers": []},
            "chart_retention_compare": {"labels": [], "selected": [], "peer": []},
            "chart_completion_compare": {"labels": [], "selected": [], "peer": []},
        }
    context = _with_nav_context(context, active_view)
    return render(request, "dashboard/index.html", context)


def download_report_pdf(request):
    active_view = _safe_view(request.GET.get("view"))
    selected_institutions = (
        request.GET.getlist("institutions")
        if "institutions" in request.GET
        else None
    )
    try:
        context = build_dashboard_context(
            institution=request.GET.get("institution", DEFAULT_INSTITUTION),
            selected_institutions=selected_institutions,
            peer_institution=request.GET.get("peer"),
            selected_year=request.GET.get("year"),
        )
    except FileNotFoundError as exc:
        context = {
            "selected_institution": DEFAULT_INSTITUTION,
            "selected_peer_display": "All Institutions (Peer Avg)",
            "selected_year_display": "All Years",
            "kpi_cards": [],
            "funnel_highlight": {"title": "Data", "message": f"Missing data file: {exc}"},
            "finding_cards": [],
            "peer_benchmark_rows": [],
            "insights": [],
            "data_issues": [f"Data file missing: {exc}"],
        }

    lines: list[str] = []
    lines.append("STEM Dashboard Report")
    lines.append(f"Generated: {datetime.now():%Y-%m-%d %H:%M}")
    lines.append("")
    lines.append(f"View: {active_view.title()}")
    lines.append(f"Institution Focus: {context.get('selected_institution')}")
    lines.append(f"Peer Comparator: {context.get('selected_peer_display')}")
    lines.append(f"Year: {context.get('selected_year_display')}")
    lines.append("")
    lines.append("Key Performance Indicators")
    for card in context.get("kpi_cards", []):
        lines.append(f"- {card.get('label')}: {card.get('value')} ({card.get('trend_text')})")
    lines.append("")
    highlight = context.get("funnel_highlight", {})
    lines.append("Pipeline Highlight")
    lines.append(f"- {highlight.get('title', 'Note')} {highlight.get('message', '')}")
    lines.append("")
    lines.append("Key Findings")
    for finding in context.get("finding_cards", [])[:8]:
        lines.append(f"- {finding.get('title')}: {finding.get('body')}")
    lines.append("")
    lines.append("Peer Benchmarks")
    for row in context.get("peer_benchmark_rows", [])[:10]:
        lines.append(
            f"- #{row.get('rank')} {row.get('institution_name')} | "
            f"Enrollment {row.get('stem_enrollment_total')} | "
            f"Yield {row.get('admissions_yield_rate')}% | "
            f"Retention {row.get('full_time_retention')}% | "
            f"Completion {row.get('completion_share_150')}% | "
            f"Status {row.get('status_label')}"
        )
    lines.append("")
    lines.append("Trend Notes")
    for note in context.get("insights", [])[:8]:
        lines.append(f"- {note}")
    lines.append("")
    lines.append("Data Quality Notes")
    for note in context.get("data_issues", [])[:8]:
        lines.append(f"- {note}")

    pdf = _make_pdf_bytes(lines)
    filename = f"stem_dashboard_report_{datetime.now():%Y%m%d_%H%M}.pdf"
    response = HttpResponse(pdf, content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response
