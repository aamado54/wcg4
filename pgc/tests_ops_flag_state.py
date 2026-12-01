from django.contrib.auth.models import User
from django.test import TestCase

from pgc.ops_flag_state import (
    dismiss_flag,
    enrich_flags_with_state,
    flag_storage_key,
    restore_flag,
)


class OpsFlagStateTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("ops", password="x")

    def test_dismiss_and_restore(self):
        key = flag_storage_key("legacy_objetivos_import", 2026, 1)
        flags = [{"code": "legacy_objetivos_import", "year": 2026, "month": 1}]
        enriched = enrich_flags_with_state(self.user, flags)
        self.assertFalse(enriched[0]["dismissed"])

        dismiss_flag(self.user, key)
        enriched = enrich_flags_with_state(self.user, flags)
        self.assertTrue(enriched[0]["dismissed"])

        restore_flag(self.user, key)
        enriched = enrich_flags_with_state(self.user, flags)
        self.assertFalse(enriched[0]["dismissed"])