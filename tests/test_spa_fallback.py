from unittest.mock import patch

from django.http import HttpResponse
from django.test import TestCase, override_settings

from arches_lingo.utils.spa_fallback import build_spa_fallback_pattern

SPA_CONTENT = b"lingo app"


@patch(
    "arches_lingo.views.root.render",
    new=lambda *args, **kwargs: HttpResponse(SPA_CONTENT),
)
class SpaFallbackTests(TestCase):
    def test_unknown_path_serves_the_app_with_not_found_status(self):
        response = self.client.get("/nonsense/path?tab=notes")

        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.content, SPA_CONTENT)

    def test_unknown_api_path_keeps_django_not_found(self):
        response = self.client.get("/api/lingo-nonsense/path")

        self.assertEqual(response.status_code, 404)
        self.assertNotEqual(response.content, SPA_CONTENT)

    def test_unknown_path_with_other_method_is_not_found(self):
        response = self.client.post("/nonsense/path")

        self.assertEqual(response.status_code, 404)
        self.assertNotEqual(response.content, SPA_CONTENT)

    def test_missing_trailing_slash_still_redirects(self):
        response = self.client.get("/auth?next=/dashboard")

        self.assertEqual(response.status_code, 301)
        self.assertEqual(response["Location"], "/auth/?next=/dashboard")

    @override_settings(APPEND_SLASH=False)
    def test_missing_trailing_slash_without_append_slash_serves_the_app(self):
        response = self.client.get("/auth")

        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.content, SPA_CONTENT)

    @override_settings(STATIC_URL="https://cdn.example.org/assets/", MEDIA_URL="")
    def test_pattern_excludes_static_and_media_path_prefixes(self):
        pattern = build_spa_fallback_pattern()

        self.assertIn("assets", pattern)
        self.assertNotIn("files", pattern)
