from django.contrib import admin

from .models import DataSnapshot, InstitutionYearMetric


@admin.register(DataSnapshot)
class DataSnapshotAdmin(admin.ModelAdmin):
    list_display = ("id", "source", "storage", "row_count", "created_at")
    search_fields = ("source", "notes")
    ordering = ("-created_at",)


@admin.register(InstitutionYearMetric)
class InstitutionYearMetricAdmin(admin.ModelAdmin):
    list_display = (
        "institution_name",
        "year",
        "source",
        "full_time_retention",
        "completion_share_150",
        "aid_avg_grant",
    )
    list_filter = ("source", "year", "institution_name")
    search_fields = ("institution_name",)
