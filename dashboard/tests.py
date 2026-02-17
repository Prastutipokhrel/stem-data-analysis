from django.test import TestCase


class DashboardViewTests(TestCase):
    def test_dashboard_home_renders(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "STEM Enrollment, Retention &amp; Completion Pipeline")

    def test_report_pdf_downloads(self):
        response = self.client.get("/report/pdf/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/pdf")
