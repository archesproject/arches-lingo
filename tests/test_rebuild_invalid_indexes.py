import importlib

from django.apps import apps
from django.db import connection
from django.test import SimpleTestCase

# these tests can be run from the command line via
# python manage.py test tests.test_rebuild_invalid_indexes --settings="tests.test_settings"

migration = importlib.import_module(
    "arches_lingo.migrations.0027_rebuild_invalid_indexes"
)


class RebuildInvalidIndexesTests(SimpleTestCase):
    # REINDEX CONCURRENTLY can't run in TestCase's transaction, and no table
    # data changes, so TransactionTestCase's flush isn't needed either.
    databases = {"default"}

    def set_index_validity(self, index_names, is_valid):
        with connection.cursor() as cursor:
            cursor.execute(
                """
                UPDATE pg_index SET indisvalid = %s
                 WHERE indexrelid = ANY(%s::regclass[])
                """,
                [is_valid, index_names],
            )
            return cursor.rowcount

    def drop_index(self, index_name):
        with connection.cursor() as cursor:
            cursor.execute(f"DROP INDEX IF EXISTS {index_name}")

    def get_invalid_indexes(self):
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT indexrelid::regclass::text FROM pg_index WHERE NOT indisvalid
                """
            )
            return [index_name for (index_name,) in cursor.fetchall()]

    def test_every_invalid_index_is_rebuilt(self):
        index_names = migration.CONCURRENTLY_BUILT_INDEXES
        self.addCleanup(self.set_index_validity, index_names, True)
        self.assertEqual(self.set_index_validity(index_names, False), len(index_names))

        with connection.schema_editor(atomic=False) as schema_editor:
            migration.rebuild_invalid_indexes(apps, schema_editor)

        self.assertEqual(self.get_invalid_indexes(), [])

    def test_the_leftover_of_an_interrupted_rebuild_is_dropped(self):
        leftover_index = "tiles_label_content_trgm_ccnew"
        with connection.cursor() as cursor:
            cursor.execute(f"CREATE INDEX {leftover_index} ON tiles (tileid)")
        self.addCleanup(self.drop_index, leftover_index)
        self.set_index_validity([leftover_index], False)

        with connection.schema_editor(atomic=False) as schema_editor:
            migration.rebuild_invalid_indexes(apps, schema_editor)

        self.assertEqual(self.get_invalid_indexes(), [])
