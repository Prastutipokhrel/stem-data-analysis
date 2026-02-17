from django.urls import path

from .views import download_report_pdf, index


urlpatterns = [
    path("", index, name="dashboard-home"),
    path("report/pdf/", download_report_pdf, name="dashboard-report-pdf"),
]
