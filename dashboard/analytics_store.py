from __future__ import annotations

import csv
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any

from django.conf import settings
from django.db import transaction

from .models import DataSnapshot, InstitutionYearMetric


METRIC_COLUMNS = [
    "source",
    "unitid",
    "institution_name",
    "year",
    "full_time_retention",
    "part_time_retention",
    "completion_share_150",
    "completers_150_count",
    "transfer_out_count",
    "still_enrolled_count",
    "no_longer_enrolled_count",
    "women_completer_share",
    "stem_enrollment_total",
    "stem_enrollment_full_time",
    "stem_enrollment_part_time",
    "stem_women_share",
    "admissions_applicants",
    "admissions_admitted",
    "admissions_enrolled",
    "admissions_admit_rate",
    "admissions_yield_rate",
    "aid_avg_grant",
    "aid_loan_percent",
    "aid_pell_percent",
    "stem_completions_total",
    "stem_completions_men",
    "stem_completions_women",
    "pipeline_retained_proxy",
    "pipeline_completion_rate_proxy",
    "retention_completion_gap",
]

CLEANED_FILE_OPTIONS = {
    "retention": ("clean_retention.csv",),
    "graduation": ("clean_graduation_pipeline.csv",),
    "enrollment": ("clean_fall_enrollment.csv",),
    "admissions": ("clean_admissions.csv",),
    "aid": ("clean_financial_aid.csv",),
    # Support both historical and updated naming conventions.
    "stem_completion": ("clean_stem_completions.csv", "clean_stem_completion.csv"),
}


class SourceUnavailableError(RuntimeError):
    pass


def _to_int(value: Any) -> int | None:
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None


def _to_float(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _safe_percent(numerator: float | None, denominator: float | None) -> float | None:
    if numerator is None or denominator in (None, 0):
        return None
    return round((numerator / denominator) * 100, 2)


def _canonical_row(source: str, institution_name: str, year: int, unitid: int | None) -> dict[str, Any]:
    row = {key: None for key in METRIC_COLUMNS}
    row["source"] = source
    row["institution_name"] = institution_name
    row["year"] = year
    row["unitid"] = unitid
    return row


def _project_parent() -> Path:
    return Path(settings.BASE_DIR).parent


def _source_available(source: str) -> bool:
    parent = _project_parent()
    if source == "raw":
        raw_dir = parent / "raw_data"
        required = [
            "Admissions.csv",
            "Fall_Enrollment.csv",
            "Completion.csv",
            "Retention_rate.csv",
            "Graduation_rate.csv",
            "Student_financial_aid.csv",
        ]
        return raw_dir.exists() and all((raw_dir / name).exists() for name in required)

    cleaned_dir = parent / "cleaned_data"
    return _resolve_cleaned_file_paths(cleaned_dir) is not None


def _resolve_cleaned_file_paths(cleaned_dir: Path) -> dict[str, Path] | None:
    if not cleaned_dir.exists():
        return None

    resolved: dict[str, Path] = {}
    for dataset_name, candidates in CLEANED_FILE_OPTIONS.items():
        selected = next((cleaned_dir / name for name in candidates if (cleaned_dir / name).exists()), None)
        if selected is None:
            return None
        resolved[dataset_name] = selected
    return resolved


def resolve_source(source: str) -> str:
    if source in {"raw", "cleaned"}:
        if not _source_available(source):
            raise SourceUnavailableError(f"{source} source files are not available.")
        return source

    # auto mode prefers cleaned for dashboard-ready shape, then raw.
    if _source_available("cleaned"):
        return "cleaned"
    if _source_available("raw"):
        return "raw"
    raise SourceUnavailableError("Neither cleaned_data nor raw_data source files are available.")


def build_institution_year_metrics(source: str) -> list[dict[str, Any]]:
    actual_source = resolve_source(source)
    if actual_source == "raw":
        records = _build_from_raw()
    else:
        records = _build_from_cleaned()
    _derive_calculated_fields(records)
    records.sort(key=lambda item: (item["institution_name"], item["year"]))
    return records


def _build_from_raw() -> list[dict[str, Any]]:
    # Reuse the raw parsers that power the live dashboard.
    from . import services

    parsed = services._parsed()
    datasets = services._datasets()

    unitid_map: dict[str, int | None] = {}
    for rows in datasets.values():
        for row in rows:
            name = row.get("Institution Name")
            if not name:
                continue
            if name in unitid_map and unitid_map[name] is not None:
                continue
            unitid_map[name] = _to_int(row.get("UnitID"))

    records_by_key: dict[tuple[str, int], dict[str, Any]] = {}

    def ensure(inst: str, year: int) -> dict[str, Any]:
        key = (inst, year)
        if key not in records_by_key:
            records_by_key[key] = _canonical_row("raw", inst, year, unitid_map.get(inst))
        return records_by_key[key]

    for inst, status_map in parsed["retention"].items():
        for year, value in status_map.get("Full-time", {}).items():
            ensure(inst, year)["full_time_retention"] = value
        for year, value in status_map.get("Part-time", {}).items():
            ensure(inst, year)["part_time_retention"] = value

    for inst, grad_map in parsed["graduation"].items():
        for year, values in grad_map.items():
            rec = ensure(inst, year)
            rec["completion_share_150"] = values.get("completion_share")
            rec["completers_150_count"] = values.get("completers")
            rec["transfer_out_count"] = values.get("transfer_out")
            rec["still_enrolled_count"] = values.get("still_enrolled")
            rec["no_longer_enrolled_count"] = values.get("no_longer_enrolled")
            rec["women_completer_share"] = values.get("women_completer_share")

    for inst, enroll_map in parsed["stem_enrollment"].items():
        for year, values in enroll_map.items():
            rec = ensure(inst, year)
            rec["stem_enrollment_total"] = values.get("all")
            rec["stem_enrollment_full_time"] = values.get("full_time")
            rec["stem_enrollment_part_time"] = values.get("part_time")
            rec["stem_women_share"] = values.get("women_share")

    for inst, admissions_map in parsed["admissions"].items():
        for year, values in admissions_map.items():
            rec = ensure(inst, year)
            rec["admissions_applicants"] = values.get("applicants")
            rec["admissions_admitted"] = values.get("admissions")
            rec["admissions_enrolled"] = values.get("enrolled")
            rec["admissions_admit_rate"] = values.get("admit_rate")
            rec["admissions_yield_rate"] = values.get("yield_rate")

    for inst, aid_map in parsed["financial_aid"].items():
        for year, values in aid_map.items():
            rec = ensure(inst, year)
            rec["aid_avg_grant"] = values.get("avg_grant")
            rec["aid_loan_percent"] = values.get("loan_percent")
            rec["aid_pell_percent"] = values.get("pell_percent")

    for inst, completion_map in parsed["stem_completion"].items():
        for year, value in completion_map.items():
            ensure(inst, year)["stem_completions_total"] = value

    return list(records_by_key.values())


def _read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as csv_file:
        return list(csv.DictReader(csv_file))


def _build_from_cleaned() -> list[dict[str, Any]]:
    base = _project_parent() / "cleaned_data"
    resolved_files = _resolve_cleaned_file_paths(base)
    if resolved_files is None:
        raise SourceUnavailableError("cleaned source files are not available.")
    rows = {name: _read_csv(path) for name, path in resolved_files.items()}

    unitid_map: dict[str, int | None] = {}
    for dataset_rows in rows.values():
        for row in dataset_rows:
            name = row.get("Institution Name")
            if not name:
                continue
            unitid_map[name] = unitid_map.get(name) or _to_int(row.get("UnitID"))

    records_by_key: dict[tuple[str, int], dict[str, Any]] = {}

    def ensure(inst: str, year: int) -> dict[str, Any]:
        key = (inst, year)
        if key not in records_by_key:
            records_by_key[key] = _canonical_row("cleaned", inst, year, unitid_map.get(inst))
        return records_by_key[key]

    for row in rows["retention"]:
        inst = row.get("Institution Name")
        year = _to_int(row.get("year"))
        status = row.get("status")
        rate = _to_float(row.get("retention_rate"))
        if not inst or year is None or rate is None:
            continue
        rec = ensure(inst, year)
        if status == "Full-time":
            rec["full_time_retention"] = rate
        elif status == "Part-time":
            rec["part_time_retention"] = rate

    graduation_bucket: dict[tuple[str, int], dict[str, Any]] = {}
    for row in rows["graduation"]:
        inst = row.get("Institution Name")
        year = _to_int(row.get("year"))
        gender = row.get("gender")
        outcome = row.get("outcome")
        count = _to_float(row.get("count"))
        if not inst or year is None or count is None or not outcome:
            continue

        bucket = graduation_bucket.setdefault(
            (inst, year),
            {
                "completers": 0.0,
                "transfer_out": 0.0,
                "still_enrolled": 0.0,
                "no_longer_enrolled": 0.0,
                "completers_men": None,
                "completers_women": None,
            },
        )

        if gender == "Grand total":
            if outcome == "Completers within 150% of normal time":
                bucket["completers"] = count
            elif outcome == "Transfer-out students":
                bucket["transfer_out"] = count
            elif outcome == "Still enrolled":
                bucket["still_enrolled"] = count
            elif outcome == "No longer enrolled":
                bucket["no_longer_enrolled"] = count
        elif outcome == "Completers within 150% of normal time":
            if gender == "Total men":
                bucket["completers_men"] = count
            elif gender == "Total women":
                bucket["completers_women"] = count

    for (inst, year), values in graduation_bucket.items():
        rec = ensure(inst, year)
        completers = values["completers"]
        transfer_out = values["transfer_out"]
        still_enrolled = values["still_enrolled"]
        no_longer = values["no_longer_enrolled"]
        total = completers + transfer_out + still_enrolled + no_longer

        rec["completers_150_count"] = completers
        rec["transfer_out_count"] = transfer_out
        rec["still_enrolled_count"] = still_enrolled
        rec["no_longer_enrolled_count"] = no_longer
        rec["completers_men_count"] = values["completers_men"]
        rec["completers_women_count"] = values["completers_women"]
        rec["completion_share_150"] = _safe_percent(completers, total)

        women = values["completers_women"]
        men = values["completers_men"]
        if women is not None and men is not None:
            rec["women_completer_share"] = _safe_percent(women, women + men)

    for row in rows["enrollment"]:
        inst = row.get("Institution Name")
        year = _to_int(row.get("year"))
        if not inst or year is None:
            continue
        total = _to_float(row.get("stem_enrollment_total"))
        full_time = _to_float(row.get("stem_enroll_full_time"))
        part_time = _to_float(row.get("stem_enroll_part_time"))
        women = _to_float(row.get("stem_enroll_women"))

        rec = ensure(inst, year)
        rec["stem_enrollment_total"] = total
        rec["stem_enrollment_full_time"] = full_time
        rec["stem_enrollment_part_time"] = part_time
        rec["stem_women_share"] = _safe_percent(women, total)

    for row in rows["admissions"]:
        inst = row.get("Institution Name")
        year = _to_int(row.get("year"))
        if not inst or year is None:
            continue

        applicants = _to_float(row.get("applicants"))
        admitted = _to_float(row.get("admissions"))
        enrolled = _to_float(row.get("enrolled"))
        admit_rate = _to_float(row.get("admit_rate"))
        yield_rate = _to_float(row.get("yield_rate"))

        rec = ensure(inst, year)
        rec["admissions_applicants"] = applicants
        rec["admissions_admitted"] = admitted
        rec["admissions_enrolled"] = enrolled
        rec["admissions_admit_rate"] = round(admit_rate * 100, 2) if admit_rate is not None and admit_rate <= 1 else admit_rate
        rec["admissions_yield_rate"] = round(yield_rate * 100, 2) if yield_rate is not None and yield_rate <= 1 else yield_rate

    for row in rows["aid"]:
        inst = row.get("Institution Name")
        year = _to_int(row.get("year"))
        if not inst or year is None:
            continue

        rec = ensure(inst, year)
        rec["aid_avg_grant"] = _to_float(row.get("avg_grant"))
        rec["aid_loan_percent"] = _to_float(row.get("loan_percent"))
        rec["aid_pell_percent"] = _to_float(row.get("pell_percent"))

    for row in rows["stem_completion"]:
        inst = row.get("Institution Name") or row.get("Institution Name ")
        year = _to_int(row.get("year"))
        total_value = _to_float(row.get("stem_completions_total"))
        if total_value is None:
            total_value = _to_float(row.get("stem_total"))
        men_value = _to_float(row.get("stem_men_total"))
        women_value = _to_float(row.get("stem_women_total"))
        if total_value is None and men_value is not None and women_value is not None:
            total_value = round(men_value + women_value, 2)
        if not inst or year is None:
            continue
        rec = ensure(inst, year)
        rec["stem_completions_total"] = total_value
        rec["stem_completions_men"] = men_value
        rec["stem_completions_women"] = women_value

        # Use direct STEM completion by gender whenever available.
        if men_value is not None:
            rec["completers_men_count"] = men_value
        if women_value is not None:
            rec["completers_women_count"] = women_value
        if men_value is not None and women_value is not None:
            rec["women_completer_share"] = _safe_percent(women_value, men_value + women_value)

    return list(records_by_key.values())


def _derive_calculated_fields(records: list[dict[str, Any]]) -> None:
    for rec in records:
        enrolled = rec.get("admissions_enrolled")
        ft_retention = rec.get("full_time_retention")
        admitted = rec.get("admissions_admitted")
        completers = rec.get("completers_150_count")
        completion_share = rec.get("completion_share_150")

        if enrolled is not None and ft_retention is not None:
            rec["pipeline_retained_proxy"] = round(enrolled * ft_retention / 100.0, 2)

        if completers is not None and admitted not in (None, 0):
            rec["pipeline_completion_rate_proxy"] = round((completers / admitted) * 100, 2)

        if ft_retention is not None and completion_share is not None:
            rec["retention_completion_gap"] = round(ft_retention - completion_share, 2)


def _ensure_output_dir(output_dir: str | Path) -> Path:
    target = Path(output_dir)
    if not target.is_absolute():
        target = Path(settings.BASE_DIR) / target
    target.mkdir(parents=True, exist_ok=True)
    return target


def save_records_csv(
    records: list[dict[str, Any]],
    source: str,
    output_dir: str | Path,
) -> tuple[Path, Path]:
    target_dir = _ensure_output_dir(output_dir)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    output_path = target_dir / f"institution_year_metrics_{source}_{timestamp}.csv"
    latest_path = target_dir / f"institution_year_metrics_{source}_latest.csv"

    with output_path.open("w", encoding="utf-8", newline="") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=METRIC_COLUMNS, extrasaction="ignore")
        writer.writeheader()
        for row in records:
            writer.writerow(row)

    shutil.copyfile(output_path, latest_path)
    return output_path, latest_path


def _rank_desc(items: list[tuple[str, float | None]]) -> dict[str, int | None]:
    valid = sorted((item for item in items if item[1] is not None), key=lambda x: x[1], reverse=True)
    ranking: dict[str, int | None] = {name: None for name, _ in items}
    for idx, (name, _) in enumerate(valid, start=1):
        ranking[name] = idx
    return ranking


def save_peer_benchmark_csv(
    records: list[dict[str, Any]],
    source: str,
    output_dir: str | Path,
) -> tuple[Path, Path] | tuple[None, None]:
    if not records:
        return None, None

    latest_year = max(rec["year"] for rec in records if rec.get("year") is not None)
    latest_rows = [rec for rec in records if rec.get("year") == latest_year]
    if not latest_rows:
        return None, None

    retention_ranks = _rank_desc(
        [(rec["institution_name"], rec.get("full_time_retention")) for rec in latest_rows]
    )
    completion_ranks = _rank_desc(
        [(rec["institution_name"], rec.get("completion_share_150")) for rec in latest_rows]
    )

    benchmark_rows = []
    for rec in sorted(latest_rows, key=lambda x: x["institution_name"]):
        name = rec["institution_name"]
        benchmark_rows.append(
            {
                "source": source,
                "year": latest_year,
                "institution_name": name,
                "full_time_retention": rec.get("full_time_retention"),
                "full_time_retention_rank": retention_ranks.get(name),
                "completion_share_150": rec.get("completion_share_150"),
                "completion_share_rank": completion_ranks.get(name),
                "pipeline_completion_rate_proxy": rec.get("pipeline_completion_rate_proxy"),
                "aid_avg_grant": rec.get("aid_avg_grant"),
            }
        )

    fieldnames = list(benchmark_rows[0].keys())
    target_dir = _ensure_output_dir(output_dir)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    output_path = target_dir / f"peer_benchmark_{source}_{latest_year}_{timestamp}.csv"
    latest_path = target_dir / f"peer_benchmark_{source}_latest.csv"

    with output_path.open("w", encoding="utf-8", newline="") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(benchmark_rows)

    shutil.copyfile(output_path, latest_path)
    return output_path, latest_path


def save_records_db(
    records: list[dict[str, Any]],
    source: str,
    storage: str,
    output_file: str = "",
    peer_file: str = "",
    notes: str = "",
) -> DataSnapshot:
    with transaction.atomic():
        snapshot = DataSnapshot.objects.create(
            source=source,
            storage=storage,
            output_file=output_file,
            peer_file=peer_file,
            row_count=len(records),
            notes=notes,
        )

        rows = []
        for rec in records:
            rows.append(
                InstitutionYearMetric(
                    snapshot=snapshot,
                    source=rec.get("source") or source,
                    unitid=rec.get("unitid"),
                    institution_name=rec.get("institution_name") or "",
                    year=rec.get("year") or 0,
                    full_time_retention=rec.get("full_time_retention"),
                    part_time_retention=rec.get("part_time_retention"),
                    completion_share_150=rec.get("completion_share_150"),
                    completers_150_count=rec.get("completers_150_count"),
                    transfer_out_count=rec.get("transfer_out_count"),
                    still_enrolled_count=rec.get("still_enrolled_count"),
                    no_longer_enrolled_count=rec.get("no_longer_enrolled_count"),
                    women_completer_share=rec.get("women_completer_share"),
                    stem_enrollment_total=rec.get("stem_enrollment_total"),
                    stem_enrollment_full_time=rec.get("stem_enrollment_full_time"),
                    stem_enrollment_part_time=rec.get("stem_enrollment_part_time"),
                    stem_women_share=rec.get("stem_women_share"),
                    admissions_applicants=rec.get("admissions_applicants"),
                    admissions_admitted=rec.get("admissions_admitted"),
                    admissions_enrolled=rec.get("admissions_enrolled"),
                    admissions_admit_rate=rec.get("admissions_admit_rate"),
                    admissions_yield_rate=rec.get("admissions_yield_rate"),
                    aid_avg_grant=rec.get("aid_avg_grant"),
                    aid_loan_percent=rec.get("aid_loan_percent"),
                    aid_pell_percent=rec.get("aid_pell_percent"),
                    stem_completions_total=rec.get("stem_completions_total"),
                    pipeline_retained_proxy=rec.get("pipeline_retained_proxy"),
                    pipeline_completion_rate_proxy=rec.get("pipeline_completion_rate_proxy"),
                    retention_completion_gap=rec.get("retention_completion_gap"),
                )
            )

        InstitutionYearMetric.objects.bulk_create(rows, batch_size=500)
    return snapshot
