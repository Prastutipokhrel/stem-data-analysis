
from django.core.management.base import BaseCommand, CommandError

from dashboard.analytics_store import (
    SourceUnavailableError,
    build_institution_year_metrics,
    resolve_source,
    save_peer_benchmark_csv,
    save_records_csv,
    save_records_db,
)


class Command(BaseCommand):
    help = (
        "Build canonical institution-year STEM metrics from raw_data or cleaned_data "
        "and persist them to CSV and/or database."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--source",
            choices=["auto", "raw", "cleaned"],
            default="auto",
            help="Input source layer. auto prefers cleaned_data, then raw_data.",
        )
        parser.add_argument(
            "--storage",
            choices=["csv", "db", "both"],
            default="both",
            help="Where to store generated metrics.",
        )
        parser.add_argument(
            "--output-dir",
            default="derived_data",
            help="Output folder for generated CSV files.",
        )

    def handle(self, *args, **options):
        requested_source = options["source"]
        storage = options["storage"]
        output_dir = options["output_dir"]

        try:
            actual_source = resolve_source(requested_source)
        except SourceUnavailableError as exc:
            raise CommandError(str(exc)) from exc

        records = build_institution_year_metrics(actual_source)
        if not records:
            raise CommandError("No records were generated from the selected source.")

        csv_main_path = ""
        csv_peer_path = ""

        if storage in {"csv", "both"}:
            main_path, _ = save_records_csv(records, actual_source, output_dir)
            peer_path, _ = save_peer_benchmark_csv(records, actual_source, output_dir)
            csv_main_path = str(main_path)
            csv_peer_path = str(peer_path) if peer_path else ""

            self.stdout.write(self.style.SUCCESS(f"Saved metrics CSV: {main_path}"))
            if peer_path:
                self.stdout.write(self.style.SUCCESS(f"Saved peer benchmark CSV: {peer_path}"))

        if storage in {"db", "both"}:
            notes = f"Generated via build_analysis_store with source={requested_source}"
            snapshot = save_records_db(
                records=records,
                source=actual_source,
                storage=storage,
                output_file=csv_main_path,
                peer_file=csv_peer_path,
                notes=notes,
            )
            self.stdout.write(self.style.SUCCESS(f"Saved DB snapshot id={snapshot.id}"))

        institutions = sorted({row["institution_name"] for row in records})
        years = sorted({row["year"] for row in records})
        self.stdout.write(
            self.style.SUCCESS(
                "Build complete: "
                f"source={actual_source}, rows={len(records)}, "
                f"institutions={len(institutions)}, years={years[0]}-{years[-1]}"
            )
        )
