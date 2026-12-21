from http import HTTPStatus
from unittest.mock import patch

from django.contrib.auth.models import Group, User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse

from arches.app.etl_modules.base_import_module import FileValidationError
from arches.app.models.models import LoadEvent

from arches_lingo.const import LINGO_ADMIN_GROUP_NAME, LINGO_EDITOR_GROUP_NAME
from arches_lingo.etl_modules.migrate_to_lingo import LingoResourceImporter
from arches_lingo.utils.skos_reimport import IGNORE
from tests import test_import_export

IMPORT_COMPLETE_MESSAGE = "Schemes and Concept Migration to Lingo Models Complete"


class ThesaurusImportViewTests(TestCase):
    """Lingo editors import without the core Arches ETL permissions."""

    @classmethod
    def setUpTestData(cls):
        test_import_export.ImportTests.register_etl_module()
        cls.lingo_editor = User.objects.create_user(username="lingo_editor_importer")
        cls.lingo_editor.groups.add(Group.objects.get(name=LINGO_EDITOR_GROUP_NAME))
        cls.lingo_admin_without_editor_group = User.objects.create_user(
            username="lingo_admin_importer"
        )
        cls.lingo_admin_without_editor_group.groups.add(
            Group.objects.get(name=LINGO_ADMIN_GROUP_NAME)
        )
        cls.user_without_lingo_group = User.objects.create_user(
            username="user_without_lingo_group"
        )
        cls.import_url = reverse("api-lingo-import")

    def post_import(self, **extra_fields):
        thesaurus_file = SimpleUploadedFile(
            "thesaurus.xml", b"<rdf:RDF/>", content_type="application/xml"
        )
        return self.client.post(
            self.import_url,
            {"file": thesaurus_file, "overwrite_option": "ignore", **extra_fields},
        )

    def test_lingo_editor_import_runs_the_etl_load_without_cli_options(self):
        written_importers = []

        def record_write(importer, request):
            written_importers.append(importer)
            return {"success": True, "data": IMPORT_COMPLETE_MESSAGE}

        self.client.force_login(self.lingo_editor)
        with patch.object(
            LingoResourceImporter, "write", autospec=True, side_effect=record_write
        ):
            response = self.post_import(
                import_identifiers="true", scheme="a-scheme", namespace_template="x"
            )

        self.assertEqual(response.status_code, HTTPStatus.OK)
        [importer] = written_importers
        self.assertEqual(importer.file.name, "thesaurus.xml")
        self.assertEqual(importer.overwrite_option, IGNORE)
        self.assertFalse(importer.import_identifiers)
        self.assertIsNone(importer.scheme_conceptid)
        self.assertEqual(importer.namespace_template, "")
        load_event = LoadEvent.objects.get(loadid=importer.loadid)
        self.assertEqual(load_event.user, self.lingo_editor)
        self.assertEqual(
            response.json(),
            {"result": IMPORT_COMPLETE_MESSAGE, "load_id": str(importer.loadid)},
        )

    def test_failed_import_returns_its_message(self):
        file_validation_error = FileValidationError(message="Not a SKOS file")
        failed_writes = (
            (
                {"success": False, "message": ValueError("Unreadable file")},
                HTTPStatus.INTERNAL_SERVER_ERROR,
                "Unreadable file",
            ),
            (
                {
                    "success": False,
                    "data": file_validation_error,
                    "message": file_validation_error.message,
                },
                HTTPStatus.BAD_REQUEST,
                "Not a SKOS file",
            ),
            (
                {
                    "success": False,
                    "message": "1 existing Schemes or Concepts cannot be overwritten",
                    "http_status": HTTPStatus.CONFLICT,
                },
                HTTPStatus.CONFLICT,
                "1 existing Schemes or Concepts cannot be overwritten",
            ),
        )
        self.client.force_login(self.lingo_editor)

        for write_result, expected_status, expected_message in failed_writes:
            with self.subTest(expected_status=expected_status):
                with patch.object(
                    LingoResourceImporter, "write", return_value=write_result
                ):
                    response = self.post_import()

                self.assertEqual(response.status_code, expected_status)
                self.assertEqual(response.json()["message"], expected_message)

    def test_unknown_overwrite_option_is_rejected(self):
        self.client.force_login(self.lingo_editor)

        response = self.post_import(overwrite_option="replace-everything")

        self.assertEqual(response.status_code, HTTPStatus.BAD_REQUEST)
        self.assertIn("replace-everything", response.json()["message"])

    def test_import_without_a_file_is_rejected(self):
        self.client.force_login(self.lingo_editor)

        response = self.client.post(self.import_url, {"overwrite_option": "ignore"})

        self.assertEqual(response.status_code, HTTPStatus.BAD_REQUEST)

    @patch.object(LingoResourceImporter, "write")
    def test_import_without_an_overwrite_option_is_rejected(self, mock_write):
        self.client.force_login(self.lingo_editor)

        for missing_option in ({}, {"overwrite_option": "  "}):
            with self.subTest(missing_option=missing_option):
                thesaurus_file = SimpleUploadedFile(
                    "thesaurus.xml", b"<rdf:RDF/>", content_type="application/xml"
                )
                response = self.client.post(
                    self.import_url, {"file": thesaurus_file, **missing_option}
                )

                self.assertEqual(response.status_code, HTTPStatus.BAD_REQUEST)
        self.assertFalse(mock_write.called)
        self.assertFalse(LoadEvent.objects.exists())

    def test_user_without_the_lingo_editor_group_cannot_import(self):
        for user in (
            self.user_without_lingo_group,
            self.lingo_admin_without_editor_group,
        ):
            with self.subTest(user=user.username):
                self.client.force_login(user)

                response = self.post_import()

                self.assertEqual(response.status_code, HTTPStatus.FORBIDDEN)
                self.assertFalse(LoadEvent.objects.exists())

    def test_anonymous_user_cannot_import(self):
        response = self.post_import()

        self.assertEqual(response.status_code, HTTPStatus.FORBIDDEN)
