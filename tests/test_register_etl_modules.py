import importlib

from django.apps import apps
from django.contrib.auth.models import Group, Permission
from django.db import connection
from django.test import TestCase
from guardian.models import GroupObjectPermission

from arches.app.models.models import ETLModule

# these tests can be run from the command line via
# python manage.py test tests.test_register_etl_modules --settings="tests.test_settings"

migration = importlib.import_module("arches_lingo.migrations.0026_register_etl_modules")

LINGO_ETL_MODULE_SLUGS = ["migrate-to-lingo", "export-lingo-resources"]


class RegisterEtlModulesTests(TestCase):
    def lingo_editor_view_permissions(self):
        return GroupObjectPermission.objects.filter(
            group=Group.objects.get(name="Lingo Editor"),
            permission=Permission.objects.get(
                codename="view_etlmodule", content_type__app_label="models"
            ),
            object_pk__in=[
                str(etl_module.pk)
                for etl_module in ETLModule.objects.filter(
                    slug__in=LINGO_ETL_MODULE_SLUGS
                )
            ],
        )

    def test_modules_are_registered_and_visible_to_lingo_editors_once(self):
        # The test database got these by running the migration.
        self.assertEqual(self.lingo_editor_view_permissions().count(), 2)

        # A host project's database: the modules were never registered.
        GroupObjectPermission.objects.filter(
            object_pk__in=[
                module_details["etlmoduleid"]
                for module_details in migration.LINGO_ETL_MODULES
            ]
        ).delete()
        ETLModule.objects.filter(slug__in=LINGO_ETL_MODULE_SLUGS).delete()

        for _ in range(2):
            with connection.schema_editor() as schema_editor:
                migration.register_lingo_etl_modules(apps, schema_editor)
                migration.grant_lingo_editor_view_permission(apps, schema_editor)

        self.assertCountEqual(
            ETLModule.objects.filter(slug__in=LINGO_ETL_MODULE_SLUGS).values_list(
                "classname", flat=True
            ),
            ["LingoResourceImporter", "LingoResourceExporter"],
        )
        self.assertEqual(self.lingo_editor_view_permissions().count(), 2)
