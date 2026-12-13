from django.test import Client, SimpleTestCase, TestCase
from django.urls import reverse

from gerencia.calc.sensibilidad2027 import (
    DEFAULT_DRIVERS,
    build_scenario_comparison,
    project_2027,
)
from gerencia.calc.sensibilidad2027.baseline import hist_value, load_baseline


class Sensibilidad2027EngineTests(SimpleTestCase):
    def test_scenario_comparison_matrix(self):
        cols = [
            {
                "code": "A",
                "title": "Uno",
                "description": "",
                "drivers": DEFAULT_DRIVERS,
            },
            {
                "code": "B",
                "title": "Dos",
                "description": "nota",
                "drivers": {**DEFAULT_DRIVERS, "rate_activa_f": 0.2},
            },
        ]
        m = build_scenario_comparison(cols, fx_usd_gtq=7.64)
        self.assertEqual(len(m["columns"]), 2)
        self.assertEqual(len(m["sections"][0]["rows"][0]["scenario_cells"]), 2)

    def test_rate_activa_raises_productos(self):
        base = project_2027(DEFAULT_DRIVERS)
        hi = dict(DEFAULT_DRIVERS)
        hi["rate_activa_f"] = DEFAULT_DRIVERS["rate_activa_f"] + 0.02
        bumped = project_2027(hi)
        self.assertGreater(
            bumped["by_bu"]["F"]["productos"],
            base["by_bu"]["F"]["productos"],
        )

    def test_otros_uses_excel_2027_reference(self):
        p = project_2027(DEFAULT_DRIVERS, fx_usd_gtq=7.64)
        hist = load_baseline()["history"]
        self.assertEqual(p["by_bu"]["F"]["otros"], hist_value(hist, "F", "otros", 2027))
        self.assertAlmostEqual(p["by_bu"]["F"]["otros"], 1180.9)

    def test_gastos_fin_divides_fondeo_gtq_by_fx(self):
        fx = 7.64
        p = project_2027(DEFAULT_DRIVERS, fx_usd_gtq=fx)
        ref = load_baseline()["history"]["F"]["gastos_fin"]["2027"]
        self.assertAlmostEqual(p["by_bu"]["F"]["gastos_fin"], ref, delta=250)

    def test_consolidated_util_changes_with_growth(self):
        base = project_2027(DEFAULT_DRIVERS)
        hi = dict(DEFAULT_DRIVERS)
        hi["growth_cartera_f"] = DEFAULT_DRIVERS["growth_cartera_f"] + 0.05
        bumped = project_2027(hi)
        self.assertNotEqual(
            bumped["by_bu"]["T"]["utilidad"],
            base["by_bu"]["T"]["utilidad"],
        )


class Sensibilidad2027ViewTests(TestCase):
    def setUp(self):
        from django.contrib.auth import get_user_model

        from gerencia.models import GerenciaProyeccion2027Scenario

        User = get_user_model()
        User.objects.create_user("caa", password="x")
        self.client = Client()
        self.client.login(username="caa", password="x")
        GerenciaProyeccion2027Scenario.objects.create(
            user=User.objects.get(username="caa"),
            code="T1",
            title="Test uno",
            description="",
            drivers=dict(DEFAULT_DRIVERS),
        )

    def test_saved_scenario_visible_from_db(self):
        resp = self.client.get(reverse("gerencia:sensibilidad_compara"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "T1")
        self.assertContains(resp, "Test uno")

    def test_sensibilidad_home_redirects_parametros(self):
        resp = self.client.get(reverse("gerencia:sensibilidad"))
        self.assertEqual(resp.status_code, 302)
        self.assertIn("parametros", resp["Location"])

    def test_sensibilidad_compara_page(self):
        resp = self.client.get(reverse("gerencia:sensibilidad_compara"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Compara escenarios")
        self.assertContains(resp, "Escenarios a comparar")
        self.assertContains(resp, 'name="compare_base"')
        self.assertContains(resp, "BASE</strong> · Escenario base")
        self.assertNotContains(resp, 'name="compare_live"')
        self.assertNotContains(resp, "En pantalla")

    def test_compara_base_toggle(self):
        session = self.client.session
        session["gerencia_sens2027_drivers"] = {
            **DEFAULT_DRIVERS,
            "rate_activa_f": DEFAULT_DRIVERS["rate_activa_f"] + 0.01,
        }
        session["gerencia_sens_live_title"] = "Prueba vivo"
        session["gerencia_sens_live_code"] = "VIVO"
        session.save()
        resp = self.client.post(
            reverse("gerencia:sensibilidad_compara"),
            {
                "action": "save_compare_selection",
                "compare_base": "on",
            },
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(self.client.session.get("gerencia_sens2027_compare_sel"), ["base"])
        cols = resp.context["compare_matrix"]["columns"]
        self.assertEqual([c["code"] for c in cols], ["BASE"])

    def test_legacy_proyeccion_still_available(self):
        resp = self.client.get(reverse("gerencia:whatif_proyeccion2027_legacy"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Narrativa")
        self.assertNotContains(resp, "Hacia 2027")

    def test_old_url_points_to_parametros(self):
        resp = self.client.get(reverse("gerencia:whatif_proyeccion2027"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Parámetros")

    def test_delete_selected_scenarios_only(self):
        from django.contrib.auth import get_user_model

        from gerencia.models import GerenciaProyeccion2027Scenario

        user = get_user_model().objects.get(username="caa")
        keep = GerenciaProyeccion2027Scenario.objects.create(
            user=user,
            code="KEEP",
            title="Mantener",
            description="",
            drivers=dict(DEFAULT_DRIVERS),
        )
        drop = GerenciaProyeccion2027Scenario.objects.create(
            user=user,
            code="DROP",
            title="Borrar",
            description="",
            drivers=dict(DEFAULT_DRIVERS),
        )
        resp = self.client.post(
            reverse("gerencia:sensibilidad_parametros"),
            {"action": "delete_scenarios", "delete_pick": [str(drop.pk)]},
        )
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(GerenciaProyeccion2027Scenario.objects.filter(pk=drop.pk).exists())
        self.assertTrue(GerenciaProyeccion2027Scenario.objects.filter(pk=keep.pk).exists())
        resp = self.client.get(reverse("gerencia:sensibilidad_parametros"))
        self.assertNotContains(resp, "Borrar")
        self.assertContains(resp, "Mantener")