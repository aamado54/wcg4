from django.test import Client, SimpleTestCase, TestCase
from django.urls import reverse

from gerencia.calc.sensibilidad2027 import DEFAULT_DRIVERS, project_2027


class Sensibilidad2027EngineTests(SimpleTestCase):
    def test_rate_activa_raises_productos(self):
        base = project_2027(DEFAULT_DRIVERS)
        hi = dict(DEFAULT_DRIVERS)
        hi["rate_activa_f"] = DEFAULT_DRIVERS["rate_activa_f"] + 0.02
        bumped = project_2027(hi)
        self.assertGreater(
            bumped["by_bu"]["F"]["productos"],
            base["by_bu"]["F"]["productos"],
        )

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

        User = get_user_model()
        User.objects.create_user("caa", password="x")
        self.client = Client()
        self.client.login(username="caa", password="x")

    def test_sensibilidad_home(self):
        resp = self.client.get(reverse("gerencia:sensibilidad"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Proyecciones 2027")

    def test_legacy_proyeccion_still_available(self):
        resp = self.client.get(reverse("gerencia:whatif_proyeccion2027_legacy"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Narrativa")
        self.assertNotContains(resp, "Hacia 2027")

    def test_old_url_points_to_sensibilidad(self):
        resp = self.client.get(reverse("gerencia:whatif_proyeccion2027"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Proyecciones 2027")