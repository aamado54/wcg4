from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings

from accounts.models import UserProfile
from core.access import can_access_risk_gerencia

User = get_user_model()


class RiskGerenciaAccessTests(TestCase):
    @override_settings(WCG_RISK_GERENCIA_USERNAMES=[])
    def test_profile_gerencia_grants_access_without_env_allowlist(self):
        user = User.objects.create_user("josem", password="x")
        user.profile.role_label = UserProfile.ROLE_GERENCIA
        user.profile.save(update_fields=["role_label"])
        self.assertTrue(can_access_risk_gerencia(user))

    @override_settings(WCG_RISK_GERENCIA_USERNAMES=[])
    def test_profile_usuario_denied_without_allowlist(self):
        user = User.objects.create_user("ops", password="x")
        user.profile.role_label = UserProfile.ROLE_USUARIO
        user.profile.save(update_fields=["role_label"])
        self.assertFalse(can_access_risk_gerencia(user))

    @override_settings(WCG_RISK_GERENCIA_USERNAMES=["legacy"])
    def test_env_allowlist_still_works(self):
        user = User.objects.create_user("legacy", password="x")
        self.assertTrue(can_access_risk_gerencia(user))