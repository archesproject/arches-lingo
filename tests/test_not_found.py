from unittest.mock import patch

from django.http import HttpResponse
from django.test import TestCase, override_settings

LINGO_APP_CONTENT = b"lingo app"


# ArchesTestRunner turns DEBUG on, which bypasses handler404.
@override_settings(DEBUG=False)
@patch(
    "arches_lingo.views.root.render",
    new=lambda *args, **kwargs: HttpResponse(LINGO_APP_CONTENT),
)
class LingoNotFoundTests(TestCase):
    def test_unknown_path_serves_the_app_with_not_found_status(self):
        response = self.client.get("/nonsense/path?tab=notes")

        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.content, LINGO_APP_CONTENT)

    def test_unknown_api_path_keeps_json_not_found(self):
        response = self.client.get("/api/lingo-nonsense/path")

        self.assertEqual(response.status_code, 404)
        self.assertEqual(response["Content-Type"], "application/json")

    def test_unknown_path_with_other_method_is_not_found(self):
        response = self.client.post("/nonsense/path")

        self.assertEqual(response.status_code, 404)
        self.assertNotEqual(response.content, LINGO_APP_CONTENT)

    def test_missing_trailing_slash_still_redirects(self):
        response = self.client.get("/auth?next=/dashboard")

        self.assertEqual(response.status_code, 301)
        self.assertEqual(response["Location"], "/auth/?next=/dashboard")
