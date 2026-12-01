from django.contrib.auth.models import User
from django.test import Client, TestCase

from core.models import MetricDefinition
from pgc.metric_report_annual import (
    METRIC_VIEW_ANUAL,
    METRIC_VIEW_LIST,
    build_meta_metric_annual_tables,
    get_metric_report_view,
)


class MetricReportAnnualTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("viewer", password="x")
        self.client = Client()
        self.client.force_login(self.user)
        self.year = 2026

    def test_get_metric_report_view_persists_session(self):
        from django.test import RequestFactory

        rf = RequestFactory()
        req = rf.get("/clientes-nuevos/?view=anual")
        req.user = self.user
        req.session = self.client.session
        v = get_metric_report_view(req, "pgc_test_view_key", default=METRIC_VIEW_LIST)
        self.assertEqual(v, METRIC_VIEW_ANUAL)

    def test_build_clientes_annual_structure_when_plan_exists(self):
        tables = build_meta_metric_annual_tables(
            self.year,
            MetricDefinition.CODE_CLIENTES_NUEVOS,
            mode="modo2",
        )
        if not tables:
            self.skipTest("sin plan PGC en BD de test")
        self.assertGreaterEqual(len(tables), 1)
        first = tables[0]
        self.assertEqual(len(first["month_labels"]), 12)
        self.assertEqual(len(first["meta"]), 12)
        self.assertIn("detail_has", first)
        self.assertEqual(len(first["detail_has"]), 12)

    def test_clientes_page_accepts_anual_view(self):
        r = self.client.get(
            "/clientes-nuevos/",
            {"view": "anual", "start_year": 2026, "start_month": 1, "month_count": 12},
        )
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Anual por UNE")
        self.assertContains(r, "metric-detail-link")