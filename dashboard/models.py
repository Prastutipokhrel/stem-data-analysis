from django.db import models


class DataSnapshot(models.Model):
    SOURCE_CHOICES = [
        ("raw", "Raw"),
        ("cleaned", "Cleaned"),
    ]

    STORAGE_CHOICES = [
        ("csv", "CSV"),
        ("db", "DB"),
        ("both", "Both"),
    ]

    created_at = models.DateTimeField(auto_now_add=True)
    source = models.CharField(max_length=20, choices=SOURCE_CHOICES)
    storage = models.CharField(max_length=20, choices=STORAGE_CHOICES)
    output_file = models.CharField(max_length=260, blank=True)
    peer_file = models.CharField(max_length=260, blank=True)
    row_count = models.PositiveIntegerField(default=0)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.source} snapshot {self.created_at:%Y-%m-%d %H:%M:%S}"


class InstitutionYearMetric(models.Model):
    snapshot = models.ForeignKey(
        DataSnapshot,
        on_delete=models.CASCADE,
        related_name="metrics",
    )
    source = models.CharField(max_length=20)
    unitid = models.IntegerField(null=True, blank=True)
    institution_name = models.CharField(max_length=200)
    year = models.IntegerField()

    full_time_retention = models.FloatField(null=True, blank=True)
    part_time_retention = models.FloatField(null=True, blank=True)
    completion_share_150 = models.FloatField(null=True, blank=True)
    completers_150_count = models.FloatField(null=True, blank=True)
    transfer_out_count = models.FloatField(null=True, blank=True)
    still_enrolled_count = models.FloatField(null=True, blank=True)
    no_longer_enrolled_count = models.FloatField(null=True, blank=True)
    women_completer_share = models.FloatField(null=True, blank=True)

    stem_enrollment_total = models.FloatField(null=True, blank=True)
    stem_enrollment_full_time = models.FloatField(null=True, blank=True)
    stem_enrollment_part_time = models.FloatField(null=True, blank=True)
    stem_women_share = models.FloatField(null=True, blank=True)

    admissions_applicants = models.FloatField(null=True, blank=True)
    admissions_admitted = models.FloatField(null=True, blank=True)
    admissions_enrolled = models.FloatField(null=True, blank=True)
    admissions_admit_rate = models.FloatField(null=True, blank=True)
    admissions_yield_rate = models.FloatField(null=True, blank=True)

    aid_avg_grant = models.FloatField(null=True, blank=True)
    aid_loan_percent = models.FloatField(null=True, blank=True)
    aid_pell_percent = models.FloatField(null=True, blank=True)

    stem_completions_total = models.FloatField(null=True, blank=True)
    pipeline_retained_proxy = models.FloatField(null=True, blank=True)
    pipeline_completion_rate_proxy = models.FloatField(null=True, blank=True)
    retention_completion_gap = models.FloatField(null=True, blank=True)

    class Meta:
        ordering = ["institution_name", "year"]
        constraints = [
            models.UniqueConstraint(
                fields=["snapshot", "institution_name", "year"],
                name="uniq_snapshot_institution_year",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.institution_name} {self.year} ({self.source})"
