from django.test import TestCase


class HealthEndpointTests(TestCase):
    def test_health_is_public_and_ok(self):
        response = self.client.get("/api/health/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok", "service": "prysma-api"})

    def test_other_api_routes_require_authentication_by_default(self):
        from rest_framework.permissions import IsAuthenticated
        from django.conf import settings

        self.assertEqual(
            settings.REST_FRAMEWORK["DEFAULT_PERMISSION_CLASSES"],
            ["rest_framework.permissions.IsAuthenticated"],
        )
        self.assertTrue(IsAuthenticated)
