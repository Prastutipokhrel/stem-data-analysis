from __future__ import annotations

import csv
import os
from pathlib import Path
from typing import Any

from django.conf import settings

from .analytics_store import METRIC_COLUMNS, SourceUnavailableError, build_institution_year_metrics


DEFAULT_INSTITUTION = "Lamar University"
ALL_YEARS_VALUE = "__all__"
ALL_INSTITUTIONS_VALUE = "__all_institutions__"
ALL_INSTITUTIONS_LABEL = "(All)"
ALL_PEERS_VALUE = "__all_peers__"
ALL_PEERS_LABEL = "All Institutions (Peer Avg)"


def _format_number(value: float | None, decimals: int = 1, suffix: str = "") -> str:
    if value is None:
        return "N/A"
    return f"{value:.{decimals}f}{suffix}"


def _corr(x_values: list[float], y_values: list[float]) -> float | None:
    if len(x_values) < 2 or len(y_values) < 2 or len(x_values) != len(y_values):
        return None

    x_mean = sum(x_values) / len(x_values)
    y_mean = sum(y_values) / len(y_values)
    numerator = 0.0
    x_var = 0.0
    y_var = 0.0

    for x_item, y_item in zip(x_values, y_values):
        x_delta = x_item - x_mean
        y_delta = y_item - y_mean
        numerator += x_delta * y_delta
        x_var += x_delta * x_delta
        y_var += y_delta * y_delta

    if x_var == 0 or y_var == 0:
        return None
    return round(numerator / ((x_var * y_var) ** 0.5), 3)


def _to_int(value: Any) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _to_float(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _records_from_derived_csv() -> list[dict[str, Any]]:
    configured_path = os.getenv("DERIVED_DATA_FILE", "").strip()
    candidates: list[Path] = []
    if configured_path:
        configured = Path(configured_path)
        candidates.append(configured if configured.is_absolute() else Path(settings.BASE_DIR) / configured)
    candidates.extend(
        [
            Path(settings.BASE_DIR) / "derived_data" / "institution_year_metrics_cleaned_latest.csv",
            Path(settings.BASE_DIR) / "derived_data" / "institution_year_metrics_raw_latest.csv",
        ]
    )

    path = next((item for item in candidates if item.exists()), None)
    if path is None:
        raise FileNotFoundError("No derived metrics CSV found. Expected derived_data/institution_year_metrics_*_latest.csv.")

    output: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8-sig", newline="") as csv_file:
        for row in csv.DictReader(csv_file):
            rec: dict[str, Any] = {}
            for column in METRIC_COLUMNS:
                value = row.get(column, "")
                if column in {"source", "institution_name"}:
                    rec[column] = value or None
                elif column in {"year", "unitid"}:
                    rec[column] = _to_int(value)
                else:
                    rec[column] = _to_float(value)
            if rec.get("institution_name") and rec.get("year") is not None:
                output.append(rec)
    return output


def _records() -> list[dict[str, Any]]:
    try:
        return build_institution_year_metrics("cleaned")
    except SourceUnavailableError:
        try:
            return _records_from_derived_csv()
        except FileNotFoundError as exc:
            raise FileNotFoundError(
                "cleaned source files are not available, and no derived metrics CSV fallback was found."
            ) from exc


def _institutions(records: list[dict[str, Any]]) -> list[str]:
    return sorted({row["institution_name"] for row in records if row.get("institution_name")})


def _rows_for_institution(records: list[dict[str, Any]], institution: str) -> list[dict[str, Any]]:
    return [row for row in records if row.get("institution_name") == institution]


def _by_year(rows: list[dict[str, Any]]) -> dict[int, dict[str, Any]]:
    output: dict[int, dict[str, Any]] = {}
    for row in rows:
        year = _to_int(row.get("year"))
        if year is not None:
            output[year] = row
    return output


def _avg(values: list[float]) -> float | None:
    if not values:
        return None
    return round(sum(values) / len(values), 1)


def _has_values(values: list[Any]) -> bool:
    return any(value is not None for value in values)


def _format_int(value: float | None) -> str:
    if value is None:
        return "N/A"
    return f"{value:,.0f}"


def _format_pct(value: float | None) -> str:
    if value is None:
        return "N/A"
    return f"{value:.1f}%"


def _pct_change(current: float | None, baseline: float | None) -> float | None:
    if current is None or baseline in (None, 0):
        return None
    return ((current - baseline) / baseline) * 100


def _fmt_points(delta: float | None) -> str:
    if delta is None:
        return "N/A"
    return f"{delta:+.1f} pts"


def _ratio_percent(numerator: float | None, denominator: float | None) -> float | None:
    if numerator is None or denominator in (None, 0):
        return None
    return round((numerator / denominator) * 100.0, 1)


def _latest_prior_year_with_metric(
    rows_by_year: dict[int, dict[str, Any]],
    target_year: int,
    metric_field: str,
) -> int | None:
    years = sorted(year for year in rows_by_year if year < target_year)
    for year in reversed(years):
        if rows_by_year[year].get(metric_field) is not None:
            return year
    return None


def _selected_list_label(selected_values: list[str], all_selected: bool) -> str:
    if all_selected:
        return ALL_INSTITUTIONS_LABEL
    if not selected_values:
        return "None"
    if len(selected_values) <= 2:
        return ", ".join(selected_values)
    return f"{selected_values[0]}, {selected_values[1]} +{len(selected_values) - 2} more"


def _peer_avg_by_year(
    records: list[dict[str, Any]],
    selected_institution: str,
    metric_field: str,
) -> dict[int, float]:
    bucket: dict[int, list[float]] = {}
    for row in records:
        if row.get("institution_name") == selected_institution:
            continue
        year = _to_int(row.get("year"))
        value = row.get(metric_field)
        if year is None or value is None:
            continue
        bucket.setdefault(year, []).append(float(value))

    return {
        year: round(sum(values) / len(values), 2)
        for year, values in bucket.items()
        if values
    }


def build_dashboard_context(
    institution: str | None,
    selected_institutions: list[str] | None,
    peer_institution: str | None,
    selected_year: str | None,
) -> dict[str, Any]:
    records = _records()
    institutions = _institutions(records)

    selected_institution = institution if institution in institutions else DEFAULT_INSTITUTION
    if selected_institution not in institutions and institutions:
        selected_institution = institutions[0]

    requested_institutions = selected_institutions or []
    valid_requested_institutions = [
        name for name in requested_institutions if name in institutions
    ]
    includes_all_institutions = (
        selected_institutions is None
        or ALL_INSTITUTIONS_VALUE in requested_institutions
        or (
            len(valid_requested_institutions) == len(institutions)
            and len(institutions) > 0
        )
    )
    if includes_all_institutions:
        selected_institutions_values = institutions[:]
    else:
        selected_institutions_values = valid_requested_institutions

    if not selected_institutions_values and selected_institution:
        selected_institutions_values = [selected_institution]
    selected_institutions_is_all = (
        len(institutions) > 0 and len(selected_institutions_values) == len(institutions)
    )

    selected_rows = _rows_for_institution(records, selected_institution)
    selected_by_year = _by_year(selected_rows)

    available_years = sorted(
        year
        for year, row in selected_by_year.items()
        if row.get("full_time_retention") is not None or row.get("part_time_retention") is not None
    )

    all_years_mode = selected_year == ALL_YEARS_VALUE
    chosen_year = None if all_years_mode else _to_int(selected_year)
    if chosen_year not in available_years:
        chosen_year = available_years[-1] if (available_years and not all_years_mode) else None
    year_for_rank = chosen_year if chosen_year is not None else (available_years[-1] if available_years else None)

    peers = [item for item in institutions if item != selected_institution]
    selected_peer_is_all = peer_institution == ALL_PEERS_VALUE or peer_institution is None
    if not peers:
        selected_peer_is_all = False

    if selected_peer_is_all:
        selected_peer = ALL_PEERS_VALUE
        selected_peer_display = ALL_PEERS_LABEL
    else:
        selected_peer = peer_institution if peer_institution in peers else (peers[0] if peers else "")
        selected_peer_display = selected_peer

    selected_record = selected_by_year.get(chosen_year or -1, {})
    if all_years_mode:
        selected_ft = _avg([float(row.get("full_time_retention")) for row in selected_by_year.values() if row.get("full_time_retention") is not None])
        selected_pt = _avg([float(row.get("part_time_retention")) for row in selected_by_year.values() if row.get("part_time_retention") is not None])
        selected_completion_share = _avg([float(row.get("completion_share_150")) for row in selected_by_year.values() if row.get("completion_share_150") is not None])
        completion_values = [float(row.get("stem_completions_total")) for row in selected_by_year.values() if row.get("stem_completions_total") is not None]
        selected_stem_completion = round(sum(completion_values), 1) if completion_values else None
        selected_yield = _avg([float(row.get("admissions_yield_rate")) for row in selected_by_year.values() if row.get("admissions_yield_rate") is not None])
    else:
        selected_ft = selected_record.get("full_time_retention")
        selected_pt = selected_record.get("part_time_retention")
        selected_completion_share = selected_record.get("completion_share_150")
        selected_stem_completion = selected_record.get("stem_completions_total")
        selected_yield = selected_record.get("admissions_yield_rate")

    # KPI cards fixed to Lamar 2024 with trend context.
    lamar_by_year = _by_year(_rows_for_institution(records, DEFAULT_INSTITUTION))
    lamar_2024 = lamar_by_year.get(2024, {})
    lamar_prev_enrollment_year = _latest_prior_year_with_metric(lamar_by_year, 2024, "stem_enrollment_total")
    lamar_prev_completion_year = _latest_prior_year_with_metric(lamar_by_year, 2024, "stem_completions_total")
    lamar_prev_retention_year = _latest_prior_year_with_metric(lamar_by_year, 2024, "full_time_retention")
    lamar_prev_enrollment = lamar_by_year.get(lamar_prev_enrollment_year or -1, {})
    lamar_prev_completion = lamar_by_year.get(lamar_prev_completion_year or -1, {})
    lamar_prev_retention = lamar_by_year.get(lamar_prev_retention_year or -1, {})

    rows_2024 = [row for row in records if _to_int(row.get("year")) == 2024]
    peer_rows_2024 = [row for row in rows_2024 if row.get("institution_name") != DEFAULT_INSTITUTION]
    peer_retention_avg_2024 = _avg(
        [float(row["full_time_retention"]) for row in peer_rows_2024 if row.get("full_time_retention") is not None]
    )
    peer_yield_avg_2024 = _avg(
        [float(row["admissions_yield_rate"]) for row in peer_rows_2024 if row.get("admissions_yield_rate") is not None]
    )

    enrollment_delta_pct = _pct_change(
        lamar_2024.get("stem_enrollment_total"),
        lamar_prev_enrollment.get("stem_enrollment_total"),
    )
    completion_delta = (
        None
        if lamar_2024.get("stem_completions_total") is None
        or lamar_prev_completion.get("stem_completions_total") is None
        else float(lamar_2024["stem_completions_total"]) - float(lamar_prev_completion["stem_completions_total"])
    )
    retention_delta = (
        None
        if lamar_2024.get("full_time_retention") is None or lamar_prev_retention.get("full_time_retention") is None
        else float(lamar_2024["full_time_retention"]) - float(lamar_prev_retention["full_time_retention"])
    )
    yield_gap = (
        None
        if lamar_2024.get("admissions_yield_rate") is None or peer_yield_avg_2024 is None
        else float(lamar_2024["admissions_yield_rate"]) - peer_yield_avg_2024
    )

    kpi_cards = [
        {
            "label": "STEM Total Enrollment",
            "value": _format_int(lamar_2024.get("stem_enrollment_total")),
            "trend_text": (
                "No prior-year enrollment baseline"
                if enrollment_delta_pct is None
                else f"{enrollment_delta_pct:+.1f}% vs {lamar_prev_enrollment_year}"
            ),
            "trend_direction": "up" if (enrollment_delta_pct is not None and enrollment_delta_pct >= 0) else "down",
            "tone": "red",
        },
        {
            "label": "STEM Completions",
            "value": _format_int(lamar_2024.get("stem_completions_total")),
            "trend_text": (
                "No prior-year completion baseline"
                if completion_delta is None
                else f"{completion_delta:+.0f} vs {lamar_prev_completion_year}"
            ),
            "trend_direction": "up" if (completion_delta is not None and completion_delta >= 0) else "down",
            "tone": "gold",
        },
        {
            "label": "1st-Year Retention",
            "value": _format_pct(lamar_2024.get("full_time_retention")),
            "trend_text": (
                "No prior-year retention baseline"
                if retention_delta is None
                else f"{_fmt_points(retention_delta)} vs {lamar_prev_retention_year}"
            ),
            "trend_direction": "up" if (retention_delta is not None and retention_delta >= 0) else "down",
            "tone": "green",
        },
        {
            "label": "Admission Yield Rate",
            "value": _format_pct(lamar_2024.get("admissions_yield_rate")),
            "trend_text": (
                "Peer yield benchmark unavailable"
                if yield_gap is None
                else f"{_fmt_points(yield_gap)} vs peer avg {peer_yield_avg_2024:.1f}%"
            ),
            "trend_direction": "up" if (yield_gap is not None and yield_gap >= 0) else "down",
            "tone": "blue",
        },
    ]

    lamar_full_time_2024 = lamar_2024.get("full_time_retention")
    lamar_part_time_2024 = lamar_2024.get("part_time_retention")
    lamar_peak_retention_rows = sorted(
        (
            (year, float(row["full_time_retention"]))
            for year, row in lamar_by_year.items()
            if row.get("full_time_retention") is not None
        ),
        key=lambda item: item[1],
        reverse=True,
    )
    lamar_peak_retention_year = lamar_peak_retention_rows[0][0] if lamar_peak_retention_rows else None
    lamar_peak_retention_value = lamar_peak_retention_rows[0][1] if lamar_peak_retention_rows else None
    peer_best_retention_row = max(
        (row for row in peer_rows_2024 if row.get("full_time_retention") is not None),
        key=lambda row: float(row["full_time_retention"]),
        default=None,
    )
    peer_best_retention_name = (
        str(peer_best_retention_row.get("institution_name"))
        if peer_best_retention_row is not None
        else "Best peer"
    )
    peer_best_retention_value = (
        float(peer_best_retention_row["full_time_retention"])
        if peer_best_retention_row is not None
        else None
    )

    retention_kpi_cards = [
        {
            "label": "Lamar Full-time Retention (2024)",
            "value": _format_pct(lamar_full_time_2024),
            "trend_text": (
                "Peer full-time benchmark unavailable"
                if peer_retention_avg_2024 is None or lamar_full_time_2024 is None
                else f"{_fmt_points(float(lamar_full_time_2024) - float(peer_retention_avg_2024))} vs peer avg {peer_retention_avg_2024:.1f}%"
            ),
            "trend_direction": (
                "up"
                if (
                    peer_retention_avg_2024 is not None
                    and lamar_full_time_2024 is not None
                    and float(lamar_full_time_2024) >= float(peer_retention_avg_2024)
                )
                else "down"
            ),
            "tone": "green",
        },
        {
            "label": "Lamar Part-time Retention (2024)",
            "value": _format_pct(lamar_part_time_2024),
            "trend_text": (
                "No part-time retention value for 2024"
                if lamar_part_time_2024 is None
                else "2024 observed value"
            ),
            "trend_direction": "flat",
            "tone": "blue",
        },
        {
            "label": "Peak Retention Year (FT)",
            "value": str(lamar_peak_retention_year) if lamar_peak_retention_year is not None else "N/A",
            "trend_text": (
                "No full-time retention history found"
                if lamar_peak_retention_value is None
                else f"{lamar_peak_retention_value:.1f}% full-time retention"
            ),
            "trend_direction": "up",
            "tone": "gold",
        },
    ]

    additional_retained_if_best_peer = None
    if (
        lamar_full_time_2024 is not None
        and peer_best_retention_value is not None
        and lamar_2024.get("stem_enrollment_total") is not None
        and float(peer_best_retention_value) > float(lamar_full_time_2024)
    ):
        additional_retained_if_best_peer = round(
            (
                (float(peer_best_retention_value) - float(lamar_full_time_2024))
                * float(lamar_2024.get("stem_enrollment_total"))
                / 100.0
            )
        )

    chart_retention_deep_dive = {
        "labels": [
            "Lamar Full-Time",
            "Lamar Part-Time",
            "Peer Average (FT)",
            f"Best Peer ({peer_best_retention_name})",
        ],
        "values": [
            lamar_full_time_2024,
            lamar_part_time_2024,
            peer_retention_avg_2024,
            peer_best_retention_value,
        ],
    }

    if lamar_full_time_2024 is None or peer_retention_avg_2024 is None:
        retention_deep_dive_note = "Insufficient 2024 retention data to benchmark Lamar against peer averages."
    else:
        retention_gap_points = float(lamar_full_time_2024) - float(peer_retention_avg_2024)
        if retention_gap_points < 0:
            retention_deep_dive_note = (
                f"Lamar's full-time retention is {abs(retention_gap_points):.1f} points below peer average."
            )
        elif retention_gap_points > 0:
            retention_deep_dive_note = (
                f"Lamar's full-time retention is {retention_gap_points:.1f} points above peer average."
            )
        else:
            retention_deep_dive_note = "Lamar's full-time retention matches the peer average."

        if (
            additional_retained_if_best_peer is not None
            and peer_best_retention_value is not None
            and peer_best_retention_name
        ):
            retention_deep_dive_note += (
                f" If retention matched {peer_best_retention_name} ({peer_best_retention_value:.1f}%), "
                f"Lamar would retain about {additional_retained_if_best_peer:,} additional students per year."
            )

    retention_rank_year = 2024
    retention_rank_rows_source = [
        row
        for row in records
        if _to_int(row.get("year")) == retention_rank_year and row.get("full_time_retention") is not None
    ]
    if not retention_rank_rows_source and year_for_rank is not None:
        retention_rank_year = year_for_rank
        retention_rank_rows_source = [
            row
            for row in records
            if _to_int(row.get("year")) == retention_rank_year and row.get("full_time_retention") is not None
        ]
    retention_rank_rows = sorted(
        ((row["institution_name"], float(row["full_time_retention"])) for row in retention_rank_rows_source),
        key=lambda item: item[1],
        reverse=True,
    )
    chart_retention_rank_2024 = {
        "labels": [item[0] for item in retention_rank_rows],
        "values": [item[1] for item in retention_rank_rows],
    }

    retention_labels = sorted(
        year
        for year, row in selected_by_year.items()
        if row.get("full_time_retention") is not None or row.get("part_time_retention") is not None
    )
    chart_retention = {
        "labels": retention_labels,
        "full_time": [selected_by_year[year].get("full_time_retention") for year in retention_labels],
        "part_time": [selected_by_year[year].get("part_time_retention") for year in retention_labels],
    }

    enrollment_labels = sorted(
        {
            _to_int(row.get("year"))
            for row in records
            if row.get("institution_name") in selected_institutions_values
            and row.get("stem_enrollment_total") is not None
            and _to_int(row.get("year")) is not None
        }
    )
    chart_enrollment_series: list[dict[str, Any]] = []
    for institution_name in selected_institutions_values:
        rows_for_chart = _rows_for_institution(records, institution_name)
        by_year_for_chart = _by_year(rows_for_chart)
        series_values = [
            by_year_for_chart.get(year, {}).get("stem_enrollment_total")
            for year in enrollment_labels
        ]
        if _has_values(series_values):
            chart_enrollment_series.append(
                {
                    "label": institution_name,
                    "data": series_values,
                }
            )
    chart_enrollment = {
        "labels": enrollment_labels,
        "series": chart_enrollment_series,
    }

    lamar_enrollment_mix_labels = sorted(
        year
        for year, row in lamar_by_year.items()
        if row.get("stem_enrollment_full_time") is not None
        or row.get("stem_enrollment_part_time") is not None
    )
    chart_lamar_enrollment_mix = {
        "labels": lamar_enrollment_mix_labels,
        "full_time": [lamar_by_year[year].get("stem_enrollment_full_time") for year in lamar_enrollment_mix_labels],
        "part_time": [lamar_by_year[year].get("stem_enrollment_part_time") for year in lamar_enrollment_mix_labels],
    }

    enrollment_gap_labels = sorted(
        year
        for year, row in selected_by_year.items()
        if row.get("stem_enrollment_total") is not None
        and row.get("stem_women_share") is not None
    )
    enrollment_men_counts: list[float] = []
    enrollment_women_counts: list[float] = []
    for year in enrollment_gap_labels:
        row = selected_by_year[year]
        total = float(row["stem_enrollment_total"])
        women_share = float(row["stem_women_share"])
        women_count = round(total * women_share / 100.0, 1)
        men_count = round(total - women_count, 1)
        enrollment_men_counts.append(men_count)
        enrollment_women_counts.append(women_count)
    chart_gender_enrollment_gap = {
        "labels": enrollment_gap_labels,
        "men": enrollment_men_counts,
        "women": enrollment_women_counts,
    }

    enrollment_2024_rows = [
        row
        for row in rows_2024
        if row.get("stem_enrollment_total") is not None
    ]
    enrollment_2024_sorted = sorted(
        ((row["institution_name"], float(row["stem_enrollment_total"])) for row in enrollment_2024_rows),
        key=lambda item: item[1],
        reverse=True,
    )
    chart_enrollment_2024_compare = {
        "labels": [item[0] for item in enrollment_2024_sorted],
        "values": [item[1] for item in enrollment_2024_sorted],
    }

    completion_labels = sorted(
        year
        for year, row in selected_by_year.items()
        if row.get("completers_150_count") is not None
    )
    chart_completion_pipeline = {
        "labels": completion_labels,
        "completers": [selected_by_year[year].get("completers_150_count") or 0.0 for year in completion_labels],
        "transfer_out": [selected_by_year[year].get("transfer_out_count") or 0.0 for year in completion_labels],
        "still_enrolled": [selected_by_year[year].get("still_enrolled_count") or 0.0 for year in completion_labels],
        "no_longer_enrolled": [selected_by_year[year].get("no_longer_enrolled_count") or 0.0 for year in completion_labels],
    }

    aid_labels = sorted(
        year for year, row in selected_by_year.items() if row.get("aid_avg_grant") is not None
    )
    chart_aid_trend = {
        "labels": aid_labels,
        "avg_grant": [selected_by_year[year].get("aid_avg_grant") for year in aid_labels],
        "loan_percent": [selected_by_year[year].get("aid_loan_percent") for year in aid_labels],
        "pell_percent": [selected_by_year[year].get("aid_pell_percent") for year in aid_labels],
    }

    admissions_labels = sorted(
        year for year, row in selected_by_year.items() if row.get("admissions_applicants") is not None
    )
    chart_admissions = {
        "labels": admissions_labels,
        "applicants": [selected_by_year[year].get("admissions_applicants") for year in admissions_labels],
        "admissions": [selected_by_year[year].get("admissions_admitted") for year in admissions_labels],
        "enrolled": [selected_by_year[year].get("admissions_enrolled") for year in admissions_labels],
        "yield_rate": [selected_by_year[year].get("admissions_yield_rate") for year in admissions_labels],
    }

    stem_completion_labels = sorted(
        year for year, row in selected_by_year.items() if row.get("stem_completions_total") is not None
    )
    chart_stem_completion = {
        "labels": stem_completion_labels,
        "values": [selected_by_year[year].get("stem_completions_total") for year in stem_completion_labels],
    }

    overview_completion_labels = sorted(
        {
            _to_int(row.get("year"))
            for row in records
            if row.get("institution_name") in institutions
            and row.get("stem_completions_total") is not None
            and _to_int(row.get("year")) is not None
        }
    )
    chart_overview_completion_series: list[dict[str, Any]] = []
    for institution_name in institutions:
        by_year_for_chart = _by_year(_rows_for_institution(records, institution_name))
        series_values = [
            by_year_for_chart.get(year, {}).get("stem_completions_total")
            for year in overview_completion_labels
        ]
        if _has_values(series_values):
            chart_overview_completion_series.append(
                {
                    "label": institution_name,
                    "data": series_values,
                }
            )
    chart_overview_completion = {
        "labels": overview_completion_labels,
        "series": chart_overview_completion_series,
    }

    gender_labels = sorted(
        year
        for year, row in selected_by_year.items()
        if row.get("stem_women_share") is not None or row.get("women_completer_share") is not None
    )
    chart_gender_equity = {
        "labels": gender_labels,
        "women_share_enrollment": [selected_by_year[year].get("stem_women_share") for year in gender_labels],
        "women_share_completers": [selected_by_year[year].get("women_completer_share") for year in gender_labels],
    }

    overview_gender_years = sorted(
        year
        for year, row in selected_by_year.items()
        if (
            row.get("stem_completions_men") is not None
            or row.get("stem_completions_women") is not None
            or (
                row.get("completers_150_count") is not None
                and (
                    row.get("completers_men_count") is not None
                    or row.get("completers_women_count") is not None
                    or row.get("women_completer_share") is not None
                )
            )
        )
    )
    overview_men_counts: list[float | None] = []
    overview_women_counts: list[float | None] = []
    for year in overview_gender_years:
        row = selected_by_year[year]
        men_count = row.get("stem_completions_men")
        women_count = row.get("stem_completions_women")
        if men_count is None:
            men_count = row.get("completers_men_count")
        if women_count is None:
            women_count = row.get("completers_women_count")
        total_count = row.get("stem_completions_total")
        if total_count is None:
            total_count = row.get("completers_150_count")
        women_share = row.get("women_completer_share")
        if women_count is None and total_count is not None and women_share is not None:
            women_count = round(float(total_count) * float(women_share) / 100.0, 1)
        if men_count is None and total_count is not None and women_count is not None:
            men_count = round(float(total_count) - float(women_count), 1)
        overview_men_counts.append(men_count)
        overview_women_counts.append(women_count)
    chart_overview_gender_completion = {
        "labels": overview_gender_years,
        "men": overview_men_counts,
        "women": overview_women_counts,
    }

    overview_pipeline_year = year_for_rank if year_for_rank is not None else 2024
    pipeline_source_row = lamar_by_year.get(overview_pipeline_year) or lamar_2024

    pipeline_grad_total_2024 = None
    if (
        pipeline_source_row.get("completers_150_count") is not None
        and pipeline_source_row.get("still_enrolled_count") is not None
        and pipeline_source_row.get("transfer_out_count") is not None
        and pipeline_source_row.get("no_longer_enrolled_count") is not None
    ):
        pipeline_grad_total_2024 = (
            float(pipeline_source_row.get("completers_150_count"))
            + float(pipeline_source_row.get("still_enrolled_count"))
            + float(pipeline_source_row.get("transfer_out_count"))
            + float(pipeline_source_row.get("no_longer_enrolled_count"))
        )

    applicants_2024 = pipeline_source_row.get("admissions_applicants")
    admitted_2024 = pipeline_source_row.get("admissions_admitted")
    enrolled_2024 = pipeline_source_row.get("admissions_enrolled")
    completed_2024 = pipeline_source_row.get("completers_150_count")
    no_longer_2024 = pipeline_source_row.get("no_longer_enrolled_count")

    overview_pipeline_steps = [
        {
            "label": "Applicants",
            "count": applicants_2024,
            "percent": 100.0 if applicants_2024 is not None else None,
            "bar_width": 100.0 if applicants_2024 is not None else 0.0,
            "tone": "blue",
        },
        {
            "label": "Admitted",
            "count": admitted_2024,
            "percent": _ratio_percent(admitted_2024, applicants_2024),
            "bar_width": _ratio_percent(admitted_2024, applicants_2024) or 0.0,
            "tone": "gold",
        },
        {
            "label": "Enrolled",
            "count": enrolled_2024,
            "percent": _ratio_percent(enrolled_2024, applicants_2024),
            "bar_width": _ratio_percent(enrolled_2024, applicants_2024) or 0.0,
            "tone": "orange",
        },
        {
            "label": "Completed (150%)",
            "count": completed_2024,
            "percent": _ratio_percent(completed_2024, pipeline_grad_total_2024),
            "bar_width": _ratio_percent(completed_2024, pipeline_grad_total_2024) or 0.0,
            "tone": "green",
        },
        {
            "label": "No Longer Enrolled",
            "count": no_longer_2024,
            "percent": _ratio_percent(no_longer_2024, pipeline_grad_total_2024),
            "bar_width": _ratio_percent(no_longer_2024, pipeline_grad_total_2024) or 0.0,
            "tone": "red",
        },
    ]

    funnel_values_selected: list[float | None] = [None, None, None, None]
    funnel_values_peer_avg: list[float | None] = [None, None, None, None]
    if all_years_mode:
        admitted_values = [float(row.get("admissions_admitted")) for row in selected_by_year.values() if row.get("admissions_admitted") is not None]
        enrolled_values = [float(row.get("admissions_enrolled")) for row in selected_by_year.values() if row.get("admissions_enrolled") is not None]
        retained_values = [float(row.get("pipeline_retained_proxy")) for row in selected_by_year.values() if row.get("pipeline_retained_proxy") is not None]
        completed_values = [float(row.get("completers_150_count")) for row in selected_by_year.values() if row.get("completers_150_count") is not None]
        funnel_values_selected = [
            round(sum(admitted_values), 1) if admitted_values else None,
            round(sum(enrolled_values), 1) if enrolled_values else None,
            round(sum(retained_values), 1) if retained_values else None,
            round(sum(completed_values), 1) if completed_values else None,
        ]

        institution_totals: dict[str, list[list[float]]] = {}
        for row in records:
            inst_name = row.get("institution_name")
            if not inst_name:
                continue
            bucket = institution_totals.setdefault(inst_name, [[], [], [], []])
            if row.get("admissions_admitted") is not None:
                bucket[0].append(float(row["admissions_admitted"]))
            if row.get("admissions_enrolled") is not None:
                bucket[1].append(float(row["admissions_enrolled"]))
            if row.get("pipeline_retained_proxy") is not None:
                bucket[2].append(float(row["pipeline_retained_proxy"]))
            if row.get("completers_150_count") is not None:
                bucket[3].append(float(row["completers_150_count"]))
        peer_totals = [[], [], [], []]
        for inst_values in institution_totals.values():
            for idx in range(4):
                if inst_values[idx]:
                    peer_totals[idx].append(sum(inst_values[idx]))
        funnel_values_peer_avg = [_avg(values) for values in peer_totals]
    elif chosen_year is not None:
        admitted = selected_record.get("admissions_admitted")
        enrolled = selected_record.get("admissions_enrolled")
        retained = selected_record.get("pipeline_retained_proxy")
        completed = selected_record.get("completers_150_count")
        funnel_values_selected = [admitted, enrolled, retained, completed]

        rows_year = [row for row in records if _to_int(row.get("year")) == chosen_year]
        peer_counts = [
            [float(row["admissions_admitted"]) for row in rows_year if row.get("admissions_admitted") is not None],
            [float(row["admissions_enrolled"]) for row in rows_year if row.get("admissions_enrolled") is not None],
            [float(row["pipeline_retained_proxy"]) for row in rows_year if row.get("pipeline_retained_proxy") is not None],
            [float(row["completers_150_count"]) for row in rows_year if row.get("completers_150_count") is not None],
        ]
        funnel_values_peer_avg = [_avg(values) for values in peer_counts]

    chart_pipeline_funnel = {
        "labels": ["Admitted", "Enrolled", "Retained (proxy)", "Completed (150%)"],
        "selected": funnel_values_selected,
        "peer_avg": funnel_values_peer_avg,
    }

    peer_rows_year = [
        row
        for row in records
        if _to_int(row.get("year")) == year_for_rank and row.get("full_time_retention") is not None
    ]
    ft_rank_rows = sorted(
        ((row["institution_name"], float(row["full_time_retention"])) for row in peer_rows_year),
        key=lambda item: item[1],
        reverse=True,
    )
    chart_peer_ft_rank = {
        "labels": [item[0] for item in ft_rank_rows],
        "values": [item[1] for item in ft_rank_rows],
    }

    completion_rows_year = [
        row for row in records if _to_int(row.get("year")) == year_for_rank and row.get("completion_share_150") is not None
    ]
    completion_rank_rows = sorted(
        ((row["institution_name"], float(row["completion_share_150"])) for row in completion_rows_year),
        key=lambda item: item[1],
        reverse=True,
    )
    chart_peer_completion_rank = {
        "labels": [item[0] for item in completion_rank_rows],
        "values": [item[1] for item in completion_rank_rows],
    }

    aid_vs_retention_years = sorted(
        year
        for year, row in selected_by_year.items()
        if row.get("aid_avg_grant") is not None and row.get("full_time_retention") is not None
    )
    selected_scatter = [
        {
            "x": selected_by_year[year].get("aid_avg_grant"),
            "y": selected_by_year[year].get("full_time_retention"),
            "label": str(year),
        }
        for year in aid_vs_retention_years
    ]

    peer_scatter = [
        {
            "x": row.get("aid_avg_grant"),
            "y": row.get("full_time_retention"),
            "label": row.get("institution_name"),
        }
        for row in records
        if _to_int(row.get("year")) == year_for_rank
        and row.get("aid_avg_grant") is not None
        and row.get("full_time_retention") is not None
        and row.get("institution_name") != selected_institution
    ]
    chart_aid_effect = {"selected": selected_scatter, "peers": peer_scatter}

    if selected_peer_is_all:
        peer_retention_avg_by_year = _peer_avg_by_year(records, selected_institution, "full_time_retention")
        compare_years_ret = sorted(
            year for year in selected_by_year
            if selected_by_year[year].get("full_time_retention") is not None and year in peer_retention_avg_by_year
        )
        chart_retention_compare = {
            "labels": compare_years_ret,
            "selected": [selected_by_year[year].get("full_time_retention") for year in compare_years_ret],
            "peer": [peer_retention_avg_by_year[year] for year in compare_years_ret],
        }

        peer_completion_avg_by_year = _peer_avg_by_year(records, selected_institution, "completion_share_150")
        compare_years_completion = sorted(
            year for year in selected_by_year
            if selected_by_year[year].get("completion_share_150") is not None and year in peer_completion_avg_by_year
        )
        chart_completion_compare = {
            "labels": compare_years_completion,
            "selected": [selected_by_year[year].get("completion_share_150") for year in compare_years_completion],
            "peer": [peer_completion_avg_by_year[year] for year in compare_years_completion],
        }
    else:
        peer_rows = _rows_for_institution(records, selected_peer)
        peer_by_year = _by_year(peer_rows)
        compare_years_ret = sorted(
            year for year in selected_by_year
            if selected_by_year[year].get("full_time_retention") is not None and peer_by_year.get(year, {}).get("full_time_retention") is not None
        )
        chart_retention_compare = {
            "labels": compare_years_ret,
            "selected": [selected_by_year[year].get("full_time_retention") for year in compare_years_ret],
            "peer": [peer_by_year[year].get("full_time_retention") for year in compare_years_ret],
        }

        compare_years_completion = sorted(
            year for year in selected_by_year
            if selected_by_year[year].get("completion_share_150") is not None and peer_by_year.get(year, {}).get("completion_share_150") is not None
        )
        chart_completion_compare = {
            "labels": compare_years_completion,
            "selected": [selected_by_year[year].get("completion_share_150") for year in compare_years_completion],
            "peer": [peer_by_year[year].get("completion_share_150") for year in compare_years_completion],
        }

    corr_grant_retention = _corr(
        [float(selected_by_year[year]["aid_avg_grant"]) for year in aid_vs_retention_years],
        [float(selected_by_year[year]["full_time_retention"]) for year in aid_vs_retention_years],
    )

    aid_completion_years = sorted(
        year
        for year, row in selected_by_year.items()
        if row.get("aid_avg_grant") is not None and row.get("completion_share_150") is not None
    )
    corr_grant_completion = _corr(
        [float(selected_by_year[year]["aid_avg_grant"]) for year in aid_completion_years],
        [float(selected_by_year[year]["completion_share_150"]) for year in aid_completion_years],
    )

    corr_peer_grant_retention = _corr(
        [float(item["x"]) for item in peer_scatter],
        [float(item["y"]) for item in peer_scatter],
    )

    insights: list[str] = []
    if len(retention_labels) >= 2:
        first = selected_by_year[retention_labels[0]].get("full_time_retention")
        last = selected_by_year[retention_labels[-1]].get("full_time_retention")
        if first is not None and last is not None:
            insights.append(
                f"Full-time retention changed by {last - first:+.1f} percentage points from {retention_labels[0]} to {retention_labels[-1]}."
            )

    if len(enrollment_labels) >= 2:
        first_total = selected_by_year[enrollment_labels[0]].get("stem_enrollment_total")
        last_total = selected_by_year[enrollment_labels[-1]].get("stem_enrollment_total")
        if first_total and last_total:
            growth = ((last_total - first_total) / first_total) * 100
            insights.append(
                f"Overall STEM enrollment changed by {growth:+.1f}% between {enrollment_labels[0]} and {enrollment_labels[-1]}."
            )

    if len(admissions_labels) >= 2:
        first_app = selected_by_year[admissions_labels[0]].get("admissions_applicants")
        last_app = selected_by_year[admissions_labels[-1]].get("admissions_applicants")
        if first_app and last_app:
            growth = ((last_app - first_app) / first_app) * 100
            insights.append(
                f"Applicants changed by {growth:+.1f}% from {admissions_labels[0]} to {admissions_labels[-1]}."
            )

    data_issues: list[str] = []
    if not stem_completion_labels:
        data_issues.append(
            f"{selected_institution} has no STEM completion records in cleaned_data, so STEM completion volume is unavailable."
        )
    data_issues.append(
        "URM/race breakdown fields are not included in cleaned_data, so equity analysis is currently gender-based only."
    )

    snapshot_row = selected_by_year.get(year_for_rank or -1, {})
    rows_for_rank_year = [
        row for row in records if _to_int(row.get("year")) == year_for_rank
    ] if year_for_rank is not None else []
    peer_yield_snapshot = _avg(
        [
            float(row["admissions_yield_rate"])
            for row in rows_for_rank_year
            if row.get("institution_name") != selected_institution
            and row.get("admissions_yield_rate") is not None
        ]
    )
    selected_yield_snapshot = snapshot_row.get("admissions_yield_rate")
    yield_gap_snapshot = (
        None
        if selected_yield_snapshot is None or peer_yield_snapshot is None
        else float(selected_yield_snapshot) - float(peer_yield_snapshot)
    )
    if yield_gap_snapshot is None:
        funnel_highlight = {
            "tone": "info",
            "title": "Yield Context:",
            "message": "Insufficient data to compare admission yield against peer average.",
        }
    elif yield_gap_snapshot < 0:
        funnel_highlight = {
            "tone": "warn",
            "title": "Key Gap:",
            "message": f"Yield is {_fmt_points(abs(yield_gap_snapshot))} below peer average for {year_for_rank}.",
        }
    else:
        funnel_highlight = {
            "tone": "good",
            "title": "Strength:",
            "message": f"Yield is {_fmt_points(yield_gap_snapshot)} above peer average for {year_for_rank}.",
        }

    selected_retention_snapshot = snapshot_row.get("full_time_retention")
    peer_retention_snapshot = _avg(
        [
            float(row["full_time_retention"])
            for row in rows_for_rank_year
            if row.get("institution_name") != selected_institution
            and row.get("full_time_retention") is not None
        ]
    )
    retention_gap_snapshot = (
        None
        if selected_retention_snapshot is None or peer_retention_snapshot is None
        else float(selected_retention_snapshot) - float(peer_retention_snapshot)
    )

    women_enrollment_share = snapshot_row.get("stem_women_share")
    women_completion_share = snapshot_row.get("women_completer_share")
    women_gap = (
        None
        if women_enrollment_share is None or women_completion_share is None
        else float(women_completion_share) - float(women_enrollment_share)
    )

    selected_years_with_enrollment = sorted(
        year
        for year, row in selected_by_year.items()
        if row.get("stem_enrollment_total") is not None
    )
    enrollment_growth = None
    if len(selected_years_with_enrollment) >= 2:
        first_year = selected_years_with_enrollment[0]
        last_year = selected_years_with_enrollment[-1]
        first_total = selected_by_year[first_year].get("stem_enrollment_total")
        last_total = selected_by_year[last_year].get("stem_enrollment_total")
        enrollment_growth = _pct_change(last_total, first_total)

    finding_cards: list[dict[str, str]] = []
    if yield_gap_snapshot is not None:
        finding_cards.append(
            {
                "tone": "warn" if yield_gap_snapshot < 0 else "good",
                "title": "Admission Yield Position",
                "body": (
                    f"{selected_institution} is {_fmt_points(abs(yield_gap_snapshot))} "
                    f"{'below' if yield_gap_snapshot < 0 else 'above'} peer average in {year_for_rank}."
                ),
            }
        )
    if retention_gap_snapshot is not None:
        finding_cards.append(
            {
                "tone": "warn" if retention_gap_snapshot < 0 else "info",
                "title": "Retention Benchmark Gap",
                "body": (
                    f"Full-time retention is {_fmt_points(abs(retention_gap_snapshot))} "
                    f"{'below' if retention_gap_snapshot < 0 else 'above'} peer average."
                ),
            }
        )
    if women_gap is not None:
        finding_cards.append(
            {
                "tone": "warn" if women_gap < -2 else "info",
                "title": "Women Representation Shift",
                "body": (
                    f"Women share among completers is {_fmt_points(women_gap)} "
                    "relative to women share in STEM enrollment."
                ),
            }
        )
    if enrollment_growth is not None:
        finding_cards.append(
            {
                "tone": "good" if enrollment_growth >= 0 else "warn",
                "title": "Long-Run Enrollment Trend",
                "body": (
                    f"STEM enrollment changed by {enrollment_growth:+.1f}% between "
                    f"{selected_years_with_enrollment[0]} and {selected_years_with_enrollment[-1]}."
                ),
            }
        )

    benchmark_rows_source = [
        row
        for row in rows_for_rank_year
        if row.get("completion_share_150") is not None
    ]
    benchmark_rows_sorted = sorted(
        benchmark_rows_source,
        key=lambda row: float(row["completion_share_150"]),
        reverse=True,
    )
    benchmark_completion_avg = _avg(
        [float(row["completion_share_150"]) for row in benchmark_rows_sorted]
    )
    peer_benchmark_rows: list[dict[str, Any]] = []
    for rank, row in enumerate(benchmark_rows_sorted, start=1):
        completion_value = float(row["completion_share_150"])
        completion_diff = (
            None if benchmark_completion_avg is None else completion_value - benchmark_completion_avg
        )
        if completion_diff is not None and completion_diff >= 2:
            status_label = "Above Avg"
            status_tone = "good"
        elif completion_diff is not None and completion_diff <= -2:
            status_label = "Below Avg"
            status_tone = "warn"
        else:
            status_label = "Average"
            status_tone = "info"
        peer_benchmark_rows.append(
            {
                "rank": rank,
                "institution_name": row.get("institution_name", ""),
                "stem_enrollment_total": row.get("stem_enrollment_total"),
                "admissions_yield_rate": row.get("admissions_yield_rate"),
                "full_time_retention": row.get("full_time_retention"),
                "completion_share_150": row.get("completion_share_150"),
                "women_share": row.get("stem_women_share"),
                "status_label": status_label,
                "status_tone": status_tone,
                "is_selected": row.get("institution_name") == selected_institution,
            }
        )

    show_charts = {
        "retention": bool(chart_retention["labels"] and _has_values(chart_retention["full_time"] + chart_retention["part_time"])),
        "enrollment": bool(
            chart_enrollment["labels"]
            and any(_has_values(item.get("data", [])) for item in chart_enrollment["series"])
        ),
        "enrollment_mix": bool(
            chart_lamar_enrollment_mix["labels"]
            and _has_values(chart_lamar_enrollment_mix["full_time"] + chart_lamar_enrollment_mix["part_time"])
        ),
        "enrollment_gap": bool(
            chart_gender_enrollment_gap["labels"]
            and _has_values(chart_gender_enrollment_gap["men"] + chart_gender_enrollment_gap["women"])
        ),
        "enrollment_2024_compare": bool(
            chart_enrollment_2024_compare["labels"]
            and _has_values(chart_enrollment_2024_compare["values"])
        ),
        "completion_pipeline": bool(
            chart_completion_pipeline["labels"]
            and _has_values(
                chart_completion_pipeline["completers"]
                + chart_completion_pipeline["transfer_out"]
                + chart_completion_pipeline["still_enrolled"]
                + chart_completion_pipeline["no_longer_enrolled"]
            )
        ),
        "pipeline_funnel": _has_values(chart_pipeline_funnel["selected"] + chart_pipeline_funnel["peer_avg"]),
        "admissions": bool(
            chart_admissions["labels"]
            and _has_values(chart_admissions["applicants"] + chart_admissions["admissions"] + chart_admissions["enrolled"] + chart_admissions["yield_rate"])
        ),
        "aid_trend": bool(
            chart_aid_trend["labels"]
            and _has_values(chart_aid_trend["avg_grant"] + chart_aid_trend["loan_percent"] + chart_aid_trend["pell_percent"])
        ),
        "overview_completion": bool(
            chart_overview_completion["labels"]
            and any(_has_values(item.get("data", [])) for item in chart_overview_completion["series"])
        ),
        "overview_gender_completion": bool(
            chart_overview_gender_completion["labels"]
            and _has_values(chart_overview_gender_completion["men"] + chart_overview_gender_completion["women"])
        ),
        "aid_effect": bool(chart_aid_effect["selected"] or chart_aid_effect["peers"]),
        "stem_completion": bool(chart_stem_completion["labels"] and _has_values(chart_stem_completion["values"])),
        "gender_equity": bool(
            chart_gender_equity["labels"]
            and _has_values(chart_gender_equity["women_share_enrollment"] + chart_gender_equity["women_share_completers"])
        ),
        "peer_ft_rank": bool(chart_peer_ft_rank["labels"] and _has_values(chart_peer_ft_rank["values"])),
        "peer_completion_rank": bool(chart_peer_completion_rank["labels"] and _has_values(chart_peer_completion_rank["values"])),
        "retention_compare": bool(chart_retention_compare["labels"] and _has_values(chart_retention_compare["selected"] + chart_retention_compare["peer"])),
        "completion_compare": bool(chart_completion_compare["labels"] and _has_values(chart_completion_compare["selected"] + chart_completion_compare["peer"])),
    }

    return {
        "institutions": institutions,
        "selected_institution": selected_institution,
        "selected_institution_filter": selected_institution,
        "selected_institutions": selected_institutions_values,
        "selected_institutions_is_all": selected_institutions_is_all,
        "selected_institutions_display": _selected_list_label(
            selected_institutions_values,
            selected_institutions_is_all,
        ),
        "all_institutions_value": ALL_INSTITUTIONS_VALUE,
        "all_institutions_label": ALL_INSTITUTIONS_LABEL,
        "selected_year": chosen_year,
        "selected_year_filter": ALL_YEARS_VALUE if all_years_mode else chosen_year,
        "selected_year_display": "All Years" if all_years_mode else chosen_year,
        "selected_year_is_all": all_years_mode,
        "all_years_value": ALL_YEARS_VALUE,
        "selected_peer": selected_peer,
        "selected_peer_filter": selected_peer,
        "selected_peer_display": selected_peer_display,
        "selected_peer_is_all": selected_peer_is_all,
        "all_peers_value": ALL_PEERS_VALUE,
        "all_peers_label": ALL_PEERS_LABEL,
        "available_years": available_years,
        "year_for_rank": year_for_rank,
        "kpi_cards": kpi_cards,
        "has_kpis": bool(kpi_cards),
        "funnel_highlight": funnel_highlight,
        "overview_pipeline_year": overview_pipeline_year,
        "overview_pipeline_steps": overview_pipeline_steps,
        "finding_cards": finding_cards,
        "peer_benchmark_rows": peer_benchmark_rows,
        "insights": insights,
        "data_issues": data_issues,
        "show_charts": show_charts,
        "correlations": {
            "grant_retention": corr_grant_retention,
            "grant_completion": corr_grant_completion,
            "peer_grant_retention": corr_peer_grant_retention,
        },
        "chart_retention": chart_retention,
        "chart_completion_pipeline": chart_completion_pipeline,
        "chart_aid_trend": chart_aid_trend,
        "chart_admissions": chart_admissions,
        "chart_enrollment": chart_enrollment,
        "chart_lamar_enrollment_mix": chart_lamar_enrollment_mix,
        "chart_gender_enrollment_gap": chart_gender_enrollment_gap,
        "chart_enrollment_2024_compare": chart_enrollment_2024_compare,
        "chart_stem_completion": chart_stem_completion,
        "chart_overview_completion": chart_overview_completion,
        "chart_gender_equity": chart_gender_equity,
        "chart_overview_gender_completion": chart_overview_gender_completion,
        "chart_pipeline_funnel": chart_pipeline_funnel,
        "chart_peer_ft_rank": chart_peer_ft_rank,
        "chart_peer_completion_rank": chart_peer_completion_rank,
        "chart_aid_effect": chart_aid_effect,
        "chart_retention_compare": chart_retention_compare,
        "chart_completion_compare": chart_completion_compare,
    }
