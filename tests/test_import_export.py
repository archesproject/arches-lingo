import json
import os
import re
import tempfile
import uuid
import zipfile
from collections import Counter
from http import HTTPStatus
from io import BytesIO, StringIO
from pathlib import Path
from unittest.mock import patch

from django.contrib.auth.models import Group, User
from django.core import management
from django.core.files.uploadedfile import InMemoryUploadedFile, SimpleUploadedFile
from django.core.management.base import CommandError
from django.db import connection
from django.http import HttpRequest
from django.test import (
    SimpleTestCase,
    TestCase,
    TransactionTestCase,
    override_settings,
)
from django.urls import reverse
from django.utils import translation
from rdflib import Graph, URIRef
from rdflib.namespace import DCTERMS, OWL, RDF, SKOS

from arches.app.datatypes.datatypes import DataTypeFactory
from arches.app.models.models import (
    DRelationType,
    EditLog,
    ETLModule,
    LoadEvent,
    Node,
    Relation,
    ResourceInstance,
    ResourceXResource,
    TileModel,
    UserXNotification,
    Value,
)
from arches.app.utils.skos import SKOSReader
from arches.extensions.controlled_lists.datatypes.datatypes import (
    Reference,
    ReferenceLabel,
)
from arches.extensions.controlled_lists.models import ListItem
from arches.extensions.querysets.models import ResourceTileTree

from arches_lingo.const import (
    CONCEPT_NAME_CONTENT_NODE,
    CONCEPT_NAME_DATA_ASSIGNMENT_OBJ_USED_NODE,
    CONCEPT_NAME_LANGUAGE_NODE,
    CONCEPT_NAME_NODEGROUP,
    CONCEPT_NAME_TYPE_NODE,
    CONCEPT_TYPE_LIST_ID,
    CONCEPT_TYPE_NODEGROUP,
    CONCEPT_TYPE_NODEID,
    CONCEPTS_GRAPH_ID,
    DELEGATED_TO_CELERY,
    EXPORT_STATUS_COMPLETE,
    EXPORT_STATUS_QUEUED,
    FACET_URI,
    GUIDE_TERM_URI,
    IDENTIFIER_TYPES_LIST_ID,
    LABEL_LIST_ID,
    LINGO_EDITOR_GROUP_NAME,
    LINGO_EXPORTER_GROUP_NAME,
    RELATION_STATUS_NODEGROUP,
    SCHEME_URI_CONTENT_NODE,
    SCHEME_URI_NODEGROUP,
    SCHEMES_GRAPH_ID,
    STATEMENT_CONTENT_NODE,
    STATEMENT_NODEGROUP,
    URI_CONTENT_NODE,
    URI_NODEGROUP,
)
from arches_lingo.etl_modules.migrate_to_lingo import (
    LingoResourceImporter,
    details as migrate_to_lingo_details,
)
from arches_lingo.etl_modules.lingo_resource_exporter import LingoResourceExporter
from arches_lingo.models import ConceptSet, ConceptSetMember
from arches_lingo.tasks import export_lingo_resources_task, reverse_lingo_load_task
from arches_lingo.utils.advanced_search import AdvancedSearchEvaluator
from arches_lingo.utils.concept_lifecycle import (
    EDITING_STATE_ID,
    LOCKED_STATE_ID,
    PUBLISHED_STATE_ID,
    RETIRED_STATE_ID,
)
from arches_lingo.utils.import_reversal import (
    LoadReversalError,
    restore_tiles_deleted_by_load,
)
from arches_lingo.utils.display_label import get_display_label
from arches_lingo.utils.skos import SKOSReader as LingoSKOSReader
from arches_lingo.utils.skos import (
    ARCHES,
    SKOSWriter,
    find_same_as_resource_ids,
    subject_uri_for,
)
from arches_lingo.utils.skos_serializer import (
    build_resource_uri_map,
    build_triples_for_resource,
)
from arches_lingo.utils.skos_import_report import SkosImportReport
from arches_lingo.utils.skos_reimport import (
    ReimportBlockedError,
    find_resource_ids_by_subject_uri,
    prepare_resources_for_reimport,
    tiles_hold_same_imported_values,
)
from tests.tests import ViewTests

from .test_settings import PROJECT_TEST_ROOT


class ImportTests(TransactionTestCase):
    # Restores the rows arches' migrations provide after another
    # TransactionTestCase's flush has cleared them; without this, setUp fails
    # looking up the default language.
    serialized_rollback = True

    @classmethod
    def register_etl_module(cls):
        """Migration 0026 registers the module; this only restores the row, for
        tests on branches that predate it."""
        ETLModule.objects.update_or_create(
            etlmoduleid=migrate_to_lingo_details["etlmoduleid"],
            defaults={
                field: value
                for field, value in migrate_to_lingo_details.items()
                if field != "etlmoduleid"
            },
        )

    def setUp(cls):
        """setUpClass doesn't work because the rollback fixture is applied after that."""
        ViewTests.load_controlled_lists()
        ViewTests.load_ontology()
        ViewTests.load_graphs()
        cls.moduleid = ETLModule.objects.get(slug="migrate-to-lingo").pk
        cls.file_name = "skos_rdf_import_example.xml"
        cls.fixture_path = Path(PROJECT_TEST_ROOT) / "fixtures" / "data" / cls.file_name

    def _assert_resources_loaded(self):
        schemes = ResourceTileTree.get_tiles(graph_slug="scheme")
        concepts = ResourceTileTree.get_tiles(graph_slug="concept")
        self.assertEqual(schemes.count(), 1)
        self.assertEqual(concepts.count(), 16)

        #### Scheme:
        test_scheme = schemes.first()

        # Labels
        label_tile_trees = test_scheme.aliased_data.appellative_status
        self.assertEqual(len(label_tile_trees), 1)
        self.assertEqual(
            "Test Thesaurus",
            label_tile_trees[0].aliased_data.appellative_status_ascribed_name_content,
        )
        # ensure default values for hidden nodes have been assigned
        self.assertIn("informational status", str(label_tile_trees[0].aliased_data))
        self.assertIn("warrant assertion event", str(label_tile_trees[0].aliased_data))

        # URIs and Identifiers
        # These nodes should NOT be populated, scheme will not have these data imported
        self.assertIsNone(test_scheme.aliased_data.uri)
        self.assertEqual(len(test_scheme.aliased_data.identifier), 0)

        ### Concepts:

        # Use Junk Sculpture because it has English and German labels & statements
        junk_sculpture = concepts.filter(
            appellative_status_ascribed_name_content__any_contains="Gerümpelplastik"
        )
        self.assertEqual(junk_sculpture.count(), 1)
        junk_sculpture = junk_sculpture.first()

        # Labels
        label_tile_trees = junk_sculpture.aliased_data.appellative_status
        self.assertEqual(len(label_tile_trees), 2)
        # ensure default values for hidden nodes have been assigned
        self.assertIn("informational status", str(label_tile_trees[0].aliased_data))
        self.assertIn("warrant assertion event", str(label_tile_trees[0].aliased_data))

        # URIs and Identifiers
        # These nodes should NOT be populated, indentifiers instead should be imported as matched concepts
        self.assertIsNone(junk_sculpture.aliased_data.uri)
        self.assertEqual(len(junk_sculpture.aliased_data.identifier), 0)

        # Statements
        statement_tile_trees = junk_sculpture.aliased_data.statement
        self.assertEqual(len(statement_tile_trees), 2)
        self.assertIn("scope note", str(statement_tile_trees[0].aliased_data))
        self.assertIn("brief texts", str(statement_tile_trees[0].aliased_data))
        self.assertIn(
            "warrant assertion event", str(statement_tile_trees[0].aliased_data)
        )

        # Type
        type_tile_tree = junk_sculpture.aliased_data.type
        self.assertIn("concept", str(type_tile_tree.aliased_data.type))
        self.assertIn("classification", str(type_tile_tree.aliased_data.type_metatype))

        # Part of scheme
        scheme = junk_sculpture.aliased_data.part_of_scheme.aliased_data.part_of_scheme
        self.assertEqual(scheme.name["en"], "Test Thesaurus")

        # Hierarchical Relationship(s)
        hierarchy = junk_sculpture.aliased_data.classification_status
        self.assertEqual(len(hierarchy), 1)
        hierarchy = hierarchy[0].aliased_data
        self.assertIn("warrant assertion event", str(hierarchy))
        parent = hierarchy.classification_status_ascribed_classification
        self.assertEqual(parent.name["en"], "Top Concept")

        # Matched Concept
        # we expect two matched concepts - one from the skos:exactMatch of the identifier,
        # and a skos:relatedMatch
        self.assertEqual(len(junk_sculpture.aliased_data.match_status), 2)

    @staticmethod
    def _serialize_to_bytes(graph, rdflib_format):
        """rdflib returns str or bytes depending on the serializer; normalize to bytes."""
        serialized = graph.serialize(format=rdflib_format)
        if isinstance(serialized, str):
            return serialized.encode("utf-8")
        return serialized

    def _upload_thesaurus_file(self, content, file_name, overwrite_option="overwrite"):
        """Drive the uploaded-file import path, returning the importer and its response."""
        load_event = LoadEvent.objects.create(
            user_id=1, etl_module_id=self.moduleid, status="running"
        )
        request = HttpRequest()
        request.method = "POST"
        request.user = User.objects.get(username="admin")
        request.POST["load_id"] = str(load_event.loadid)
        request.POST["module"] = str(self.moduleid)
        request.POST["overwrite_option"] = overwrite_option
        request.POST["action"] = "write"
        request.FILES = {
            "file": InMemoryUploadedFile(
                file=BytesIO(content),
                field_name="file",
                name=file_name,
                content_type="application/octet-stream",
                size=len(content),
                charset=None,
            )
        }

        importer = LingoResourceImporter(request=request)
        return importer, load_event, importer.write(request=request)

    def _assert_typed_relation_loaded(self):
        """Assert that a GVP typed associative relation (gvp:aat2285_practiced-studied_by)
        from the test fixture is imported with its relation type set on the subject
        concept's relation_status tile.

        The fixture has:
          <Example Concept 2>  gvp:aat2285_practiced-studied_by  <Example Concept 1>

        These relations read in one direction, and SKOSWriter exports a
        relation_status tile with its own concept as the subject, so the tile
        lives on the subject (Example Concept 2) with ascribed_comparate pointing
        to the object (Example Concept 1). The object gets a counterpart with the
        same type, as it would if the relationship were made in the interface.
        """
        concepts = ResourceTileTree.get_tiles(graph_slug="concept")
        for concept_name, related_concept_name in (
            ("Example Concept 2", "Example Concept 1"),
            ("Example Concept 1", "Example Concept 2"),
        ):
            concept = concepts.get(
                appellative_status_ascribed_name_content__any_contains=concept_name
            )
            relations = concept.aliased_data.relation_status
            self.assertEqual(len(relations), 1)
            relation_data = relations[0].aliased_data
            comparate = relation_data.relation_status_ascribed_comparate
            self.assertEqual(comparate.name["en"], related_concept_name)
            # The controlled list item for aat2285 is "practiced/studied by - role"
            self.assertIn(
                "practiced", str(relation_data.relation_status_ascribed_relation)
            )

    def _tile_snapshot(self):
        return {
            tile.pk: (tile.data, tile.parenttile_id, tile.sortorder)
            for tile in TileModel.objects.all()
        }

    def _assert_undoing_an_overwrite_restores_what_it_replaced(self, file_data):
        # Overwrite keeps a statement the file carries unchanged, so the
        # statement is edited first for the file to replace it
        statement_tile = TileModel.objects.get(
            nodegroup_id=STATEMENT_NODEGROUP,
            **{
                f"data__{STATEMENT_CONTENT_NODE}__startswith": (
                    "Dating system based on a year"
                )
            },
        )
        statement_tile.data[STATEMENT_CONTENT_NODE] = "An edited note"
        TileModel.objects.filter(pk=statement_tile.pk).update(data=statement_tile.data)
        provenance_tile = TileModel(
            resourceinstance_id=statement_tile.resourceinstance_id,
            nodegroup=Node.objects.get(
                graph_id=CONCEPTS_GRAPH_ID, alias="statement_data_assignment_statement"
            ).nodegroup,
            parenttile=statement_tile,
            data={},
        )
        provenance_tile.save()
        tiles_before_overwrite = self._tile_snapshot()
        relationship_count = ResourceXResource.objects.count()

        importer, load_event, response = self._upload_thesaurus_file(
            file_data, self.file_name
        )
        self.assertTrue(response["success"], response.get("message"))
        self.assertFalse(TileModel.objects.filter(pk=provenance_tile.pk).exists())
        tiles_after_overwrite = self._tile_snapshot()
        load_event.refresh_from_db()
        status_after_overwrite = load_event.status

        # Nothing is restored when Arches' reversal could not remove the
        # replacements, which it reports only by logging the error.
        # The search documents Arches' reversal removed are rewritten.
        with (
            patch(
                "arches_lingo.utils.import_reversal.reverse_edit_log_entries",
                return_value=0,
            ),
            patch(
                "arches_lingo.utils.import_reversal.index_resources"
            ) as mock_index_resources,
        ):
            with self.assertRaises(LoadReversalError):
                importer.reverse_load(load_event.loadid)
        self.assertEqual(
            set(map(str, mock_index_resources.call_args.args[0])),
            set(
                EditLog.objects.filter(transactionid=load_event.loadid).values_list(
                    "resourceinstanceid", flat=True
                )
            ),
        )
        self.assertEqual(self._tile_snapshot(), tiles_after_overwrite)
        load_event.refresh_from_db()
        self.assertEqual(load_event.status, status_after_overwrite)

        request = HttpRequest()
        request.method = "POST"
        request.user = User.objects.get(username="admin")
        with patch(
            "arches.app.utils.task_management.check_if_celery_available",
            return_value=False,
        ):
            response = importer.reverse(request)
        self.assertTrue(response["success"], response.get("data"))
        self.assertEqual(self._tile_snapshot(), tiles_before_overwrite)
        self.assertEqual(ResourceXResource.objects.count(), relationship_count)
        self._assert_resources_loaded()
        load_event.refresh_from_db()
        self.assertEqual(load_event.status, "unloaded")

    def test_lingo_resource_importer(self):
        """
        This test is really several tests in one, but due to trouble with TransactionTestCase
        & database rollbacks, they have to be run sequentially in one test method, relying
        on the reverse load functionality of the base importer to clean up between tests.
        A second test method on this class would fail in setUp, because the flush between
        test methods empties the languages table that the migrations populate.

        The cases being tested here:
        1. Management command path, importing from a SKOS RDF file.
        2. HTTP Request path, importing from a SKOS RDF file upload.
        3. Migrate Concepts & Schemes from RDM
        4. Ensure that an import failure sends a notification to the user
        5. Importing the same thesaurus serialized as Turtle and as N-Triples
        6. Rejecting uploads that are not a supported RDF serialization
        7. Re-importing a file: overwrite, undoing an overwrite, ignore, a failed
           save, refusing uneditable resources, and leaving a Locked scheme
           Locked
        """

        # 1. Test Import from SKOS via management command path
        self.assertEqual(ResourceTileTree.get_tiles(graph_slug="scheme").count(), 0)
        self.assertEqual(ResourceTileTree.get_tiles(graph_slug="concept").count(), 0)
        self.assertEqual(LoadEvent.objects.count(), 0)
        stdout = StringIO()
        management.call_command(
            "packages",
            operation="import_lingo_resources",
            source=str(self.fixture_path),
            overwrite=True,
            stdout=stdout,
        )
        self._assert_resources_loaded()
        self._assert_typed_relation_loaded()
        print("Test import from CLI completed.\n")

        # Reverse load to clear out the loaded resources
        loadid = LoadEvent.objects.first().loadid
        importer = LingoResourceImporter(load_id=loadid, userid=1)
        importer.reverse_load(loadid=loadid)

        # Confirm resources have been removed before moving on to next test
        self.assertEqual(ResourceTileTree.get_tiles(graph_slug="scheme").count(), 0)
        self.assertEqual(ResourceTileTree.get_tiles(graph_slug="concept").count(), 0)

        # 2. Test Import from SKOS via HTTP Request path
        self.client.login(username="admin", password="admin")
        start_event0 = LoadEvent.objects.create(
            user_id=1, etl_module_id=self.moduleid, status="running"
        )
        request0 = HttpRequest()
        request0.method = "POST"
        request0.user = User.objects.get(username="admin")
        request0.POST["load_id"] = str(start_event0.loadid)
        request0.POST["module"] = str(self.moduleid)
        request0.POST["overwrite_option"] = "overwrite"
        request0.POST["action"] = "write"

        with open(self.fixture_path, "rb") as file:
            file_data = file.read()
        inmemory_file = InMemoryUploadedFile(
            file=BytesIO(file_data),
            field_name="file",
            name=self.file_name,
            content_type="application/xml",
            size=len(file_data),
            charset=None,
        )
        request0.FILES = {"file": inmemory_file}

        importer = LingoResourceImporter(request=request0)
        write_request0 = importer.write(request=request0)
        self.assertTrue(write_request0["success"])
        self._assert_resources_loaded()
        self._assert_typed_relation_loaded()
        print("Test import from Lingo UI completed.\n")

        # Reverse load to clear out the loaded resources
        importer.reverse_load(loadid=start_event0.loadid)

        # Confirm resources have been removed before moving on to next test
        self.assertEqual(ResourceTileTree.get_tiles(graph_slug="scheme").count(), 0)
        self.assertEqual(ResourceTileTree.get_tiles(graph_slug="concept").count(), 0)

        # 3. Test Migrate Concepts & Schemes from RDM
        skos = SKOSReader()
        rdf = skos.read_file(str(self.fixture_path))
        skos.save_concepts_from_skos(rdf)
        test_scheme = Value.objects.get(value="Test Thesaurus")

        # 3a. mock matched concept relation because skos import doesn't create it
        related_match = DRelationType.objects.get(relationtype="relatedMatch")
        related = DRelationType.objects.get(relationtype="related")
        junk_sculpture = Value.objects.get(value="junk sculpture").concept
        example_concept_1 = Value.objects.get(value="Example Concept 1").concept
        Relation(
            conceptfrom=junk_sculpture,
            conceptto=example_concept_1,
            relationtype=related_match,
        ).save()
        Relation(
            conceptfrom=junk_sculpture,
            conceptto=example_concept_1,
            relationtype=related,
        ).save()

        start_event1 = LoadEvent.objects.create(
            user_id=1, etl_module_id=self.moduleid, status="running"
        )
        request1 = HttpRequest()
        request1.method = "POST"
        request1.user = User.objects.get(username="admin")
        request1.POST["load_id"] = str(start_event1.loadid)
        request1.POST["module"] = str(self.moduleid)
        request1.POST["overwrite_option"] = "overwrite"
        request1.POST["action"] = "write"
        request1.POST["scheme"] = str(test_scheme.concept_id)

        importer = LingoResourceImporter(request=request1)
        write_request1 = importer.write(request=request1)
        self.assertTrue(write_request1["success"])
        self._assert_resources_loaded()
        for concept, related_concept in (
            (junk_sculpture, example_concept_1),
            (example_concept_1, junk_sculpture),
        ):
            relation_tile = TileModel.objects.get(
                resourceinstance_id=concept.pk, nodegroup_id=RELATION_STATUS_NODEGROUP
            )
            self.assertIn(str(related_concept.pk), str(relation_tile.data))
        print("Test migrate from RDM completed.\n")
        importer.reverse_load(loadid=start_event1.loadid)

        # 4. test_import_failure_sends_notification(self):
        admin_user = User.objects.get(username="admin")

        load_event = LoadEvent.objects.create(
            user_id=1, etl_module_id=self.moduleid, status="running"
        )
        request = HttpRequest()
        request.method = "POST"
        request.user = admin_user
        request.POST["load_id"] = str(load_event.loadid)
        request.POST["module"] = str(self.moduleid)
        request.POST["overwrite_option"] = "overwrite"
        request.POST["action"] = "write"
        # No file or scheme provided — triggers the return_with_error path

        importer = LingoResourceImporter(request=request)
        response = importer.write(request=request)

        self.assertFalse(response["success"])
        latest_notification = (
            UserXNotification.objects.filter(recipient=admin_user)
            .order_by("-notif__created")
            .first()
            .notif
        )
        self.assertIn("Import failed", latest_notification.message)

        # 5. Test import of the non-XML SKOS serializations
        # These are serialized from the RDF/XML fixture so that every format under
        # test describes the same graph, and none of them can drift from the
        # resource counts asserted by _assert_resources_loaded.
        source_graph = Graph()
        source_graph.parse(source=str(self.fixture_path), format="xml")

        for extension, rdflib_format in ((".ttl", "turtle"), (".nt", "nt")):
            with self.subTest(extension=extension):
                importer, load_event, response = self._upload_thesaurus_file(
                    self._serialize_to_bytes(source_graph, rdflib_format),
                    f"skos_rdf_import_example{extension}",
                )
                self.assertTrue(response["success"], response.get("message"))
                self._assert_resources_loaded()
                print(f"Test import of {extension} completed.\n")

                importer.reverse_load(loadid=load_event.loadid)
                self.assertEqual(
                    ResourceTileTree.get_tiles(graph_slug="scheme").count(), 0
                )
                self.assertEqual(
                    ResourceTileTree.get_tiles(graph_slug="concept").count(), 0
                )

        # 6. Test rejection of uploads that are not a supported RDF serialization
        # An extension outside the allowlist is rejected before any parsing.
        _, _, response = self._upload_thesaurus_file(
            self._serialize_to_bytes(source_graph, "turtle"),
            "skos_rdf_import_example.txt",
        )
        self.assertFalse(response["success"])
        self.assertIn("not supported", str(response["message"]))

        # Binary content is rejected even when it carries an allowed extension.
        png_bytes = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
        _, _, response = self._upload_thesaurus_file(
            png_bytes, "skos_rdf_import_example.ttl"
        )
        self.assertFalse(response["success"])
        self.assertIn("not a text-based RDF serialization", str(response["message"]))

        # 7. Re-importing the same file matches resources by subject URI.
        # The fixture's URIs embed UUIDs, which would be matched on their own,
        # so they are rewritten without one to exercise the URI lookup.
        with open(self.fixture_path, "rb") as file:
            file_data = re.sub(
                rb"http://localhost:8000/([0-9a-f-]{36})",
                lambda match: b"https://example.org/thesaurus/"
                + match.group(1).replace(b"-", b""),
                file.read(),
            )
        _, _, response = self._upload_thesaurus_file(file_data, self.file_name)
        self.assertTrue(response["success"], response.get("message"))
        resource_ids = set(ResourceInstance.objects.values_list("pk", flat=True))
        tile_count = TileModel.objects.count()
        type_tile_ids = set(
            TileModel.objects.filter(nodegroup_id=CONCEPT_TYPE_NODEGROUP).values_list(
                "pk", flat=True
            )
        )
        label_tile_ids_by_content = dict(
            TileModel.objects.filter(nodegroup_id=CONCEPT_NAME_NODEGROUP).values_list(
                f"data__{CONCEPT_NAME_CONTENT_NODE}", "pk"
            )
        )
        changed_file_data = file_data.replace(
            b'"value": "junk sculpture"}', b'"value": "junk sculptures"}'
        )

        # 7a. Overwrite replaces the SKOS-sourced tiles that changed, logs the
        # deletes, keeps the rest and leaves no stale legacy id error behind
        importer, load_event, response = self._upload_thesaurus_file(
            changed_file_data, self.file_name
        )
        self.assertTrue(response["success"], response.get("message"))
        self.assertEqual(
            set(
                EditLog.objects.filter(
                    transactionid=importer.loadid, edittype="tile delete"
                ).values_list("tileinstanceid", flat=True)
            ),
            {str(label_tile_ids_by_content.pop("junk sculpture"))},
        )
        load_event.refresh_from_db()
        self.assertIsNone(load_event.error_message)
        self._assert_resources_loaded()
        self.assertEqual(
            set(ResourceInstance.objects.values_list("pk", flat=True)), resource_ids
        )
        self.assertEqual(TileModel.objects.count(), tile_count)
        self.assertEqual(
            set(
                TileModel.objects.filter(
                    nodegroup_id=CONCEPT_TYPE_NODEGROUP
                ).values_list("pk", flat=True)
            ),
            type_tile_ids,
        )
        self.assertLessEqual(
            set(label_tile_ids_by_content.values()),
            set(
                TileModel.objects.filter(
                    nodegroup_id=CONCEPT_NAME_NODEGROUP
                ).values_list("pk", flat=True)
            ),
        )

        # 7b. Undoing an overwrite puts back the tiles it replaced, including
        # the child tiles their delete cascaded to
        self._assert_undoing_an_overwrite_restores_what_it_replaced(file_data)

        # 7c. Ignore leaves existing resources untouched
        tile_ids = set(TileModel.objects.values_list("pk", flat=True))
        _, _, response = self._upload_thesaurus_file(
            file_data, self.file_name, overwrite_option="ignore"
        )
        self.assertTrue(response["success"], response.get("message"))
        self.assertEqual(set(TileModel.objects.values_list("pk", flat=True)), tile_ids)

        # ...except to add a relationship they lack, which undoing removes again
        relation_tiles = TileModel.objects.filter(
            nodegroup_id=RELATION_STATUS_NODEGROUP
        )
        relation_tile_count = relation_tiles.count()
        relation_tiles.first().delete()
        importer, load_event, response = self._upload_thesaurus_file(
            file_data, self.file_name, overwrite_option="ignore"
        )
        self.assertTrue(response["success"], response.get("message"))
        self.assertEqual(relation_tiles.count(), relation_tile_count)
        self.assertEqual(TileModel.objects.count(), len(tile_ids))
        importer.reverse_load(load_event.loadid)
        self.assertEqual(relation_tiles.count(), relation_tile_count - 1)
        self._assert_resources_loaded()
        tile_ids = set(TileModel.objects.values_list("pk", flat=True))

        # 7d. A failed save keeps the replaced tiles and re-enables the triggers
        with patch(
            "arches_lingo.utils.skos_reimport.staging_to_tile",
            side_effect=Exception("save failed"),
        ):
            # The file still says "junk sculpture", so a label tile is replaced
            _, _, response = self._upload_thesaurus_file(file_data, self.file_name)
        self.assertFalse(response["success"])
        self.assertEqual(set(TileModel.objects.values_list("pk", flat=True)), tile_ids)
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT bool_and(tgenabled = 'O') FROM pg_trigger WHERE tgname IN "
                "('__arches_check_excess_tiles_trigger', "
                "'__arches_trg_update_spatial_attributes')"
            )
            self.assertTrue(cursor.fetchone()[0])

        # 7e. An unrecognized -ow value is refused rather than read as Overwrite
        with self.assertRaises(CommandError):
            management.call_command(
                "packages",
                operation="import_lingo_resources",
                source=str(self.fixture_path),
                overwrite="maybe",
            )

        # 7f. Overwrite refuses resources whose lifecycle state forbids editing
        scheme = ResourceInstance.objects.get(graph_id=SCHEMES_GRAPH_ID)
        scheme.resource_instance_lifecycle_state_id = PUBLISHED_STATE_ID
        scheme.save()
        _, _, response = self._upload_thesaurus_file(file_data, self.file_name)
        self.assertFalse(response["success"])
        self.assertIn("cannot be overwritten", str(response["message"]))
        self.assertEqual(response["http_status"], HTTPStatus.CONFLICT)
        self.assertEqual(set(TileModel.objects.values_list("pk", flat=True)), tile_ids)

        # 7g. Ignore with identifier setup leaves an existing Locked scheme
        # Locked: none of its resources were created by the load
        scheme.resource_instance_lifecycle_state_id = LOCKED_STATE_ID
        scheme.save()
        with tempfile.NamedTemporaryFile(suffix=".xml") as rewritten_file:
            rewritten_file.write(file_data)
            rewritten_file.flush()
            management.call_command(
                "packages",
                operation="import_lingo_resources",
                source=rewritten_file.name,
                overwrite="ignore",
                import_identifiers=True,
                stdout=StringIO(),
            )
        scheme.refresh_from_db()
        self.assertEqual(scheme.resource_instance_lifecycle_state_id, LOCKED_STATE_ID)

        # 8. Lingo's own export of a published scheme names its concepts by
        # their minted URIs, which re-importing matches to the same concepts
        self._assert_export_of_published_scheme_reimports_in_place(scheme)

    def _assert_export_of_published_scheme_reimports_in_place(self, scheme):
        lingo_resources = ResourceInstance.objects.filter(
            graph_id__in=[SCHEMES_GRAPH_ID, CONCEPTS_GRAPH_ID]
        )
        lingo_resources.update(legacyid=None)
        minted_uris_by_concept_id = {
            concept_id: f"https://lingo.example/schemes/test/concepts/{index}"
            for index, concept_id in enumerate(
                lingo_resources.filter(graph_id=CONCEPTS_GRAPH_ID).values_list(
                    "pk", flat=True
                )
            )
        }
        TileModel.objects.bulk_create(
            TileModel(
                resourceinstance_id=concept_id,
                nodegroup_id=URI_NODEGROUP,
                data={URI_CONTENT_NODE: minted_uri},
            )
            for concept_id, minted_uri in minted_uris_by_concept_id.items()
        )
        junk_sculpture_label = TileModel.objects.get(
            nodegroup_id=CONCEPT_NAME_NODEGROUP,
            **{f"data__{CONCEPT_NAME_CONTENT_NODE}": "Gerümpelplastik"},
        )
        label_source = [{"resourceId": str(scheme.pk), "resourceXresourceId": ""}]
        junk_sculpture_label.data[CONCEPT_NAME_DATA_ASSIGNMENT_OBJ_USED_NODE] = (
            label_source
        )
        TileModel.objects.filter(pk=junk_sculpture_label.pk).update(
            data=junk_sculpture_label.data
        )

        exported_graph = Graph().parse(
            data=LingoResourceExporter()._export_as_skos(str(scheme.pk), "xml")[0][
                "content"
            ],
            format="xml",
        )
        junk_sculpture_uri = URIRef(
            minted_uris_by_concept_id[junk_sculpture_label.resourceinstance_id]
        )
        exported_graph.add((junk_sculpture_uri, DCTERMS.type, URIRef(FACET_URI)))
        resource_ids = set(lingo_resources.values_list("pk", flat=True))
        tile_count = TileModel.objects.count()

        # 8a. Overwrite refuses published concepts it matched through owl:sameAs
        lingo_resources.update(resource_instance_lifecycle_state_id=PUBLISHED_STATE_ID)
        _, _, response = self._upload_thesaurus_file(
            self._serialize_to_bytes(exported_graph, "xml"), "export.xml"
        )
        self.assertFalse(response["success"])
        self.assertIn("cannot be overwritten", str(response["message"]))
        self.assertEqual(
            set(lingo_resources.values_list("pk", flat=True)), resource_ids
        )

        # 8b. Overwrite of editable concepts updates them in place, keeping the
        # provenance of unchanged labels and taking the type the file states.
        # A retired concept is left as it is. It also holds another concept's
        # URI as legacy id, as a copy an earlier import made would, which must
        # not fail the load.
        lingo_resources.update(resource_instance_lifecycle_state_id=EDITING_STATE_ID)
        retired_concept_id, copied_concept_id = [
            concept_id
            for concept_id in minted_uris_by_concept_id
            if concept_id != junk_sculpture_label.resourceinstance_id
        ][:2]
        lingo_resources.filter(pk=retired_concept_id).update(
            resource_instance_lifecycle_state_id=RETIRED_STATE_ID
        )
        lingo_resources.filter(pk=retired_concept_id).update(
            legacyid=minted_uris_by_concept_id[copied_concept_id]
        )
        retired_concept_tiles = dict(
            TileModel.objects.filter(
                resourceinstance_id=retired_concept_id
            ).values_list("pk", "data")
        )
        importer, load_event, response = self._upload_thesaurus_file(
            self._serialize_to_bytes(exported_graph, "xml"), "export.xml"
        )
        self.assertTrue(response["success"], response.get("message"))
        load_event.refresh_from_db()
        self.assertIsNone(load_event.error_message)
        self.assertEqual(importer.import_report.retired_concept_count, 1)
        self.assertEqual(
            dict(
                TileModel.objects.filter(
                    resourceinstance_id=retired_concept_id
                ).values_list("pk", "data")
            ),
            retired_concept_tiles,
        )
        self.assertEqual(
            set(lingo_resources.values_list("pk", flat=True)), resource_ids
        )
        self.assertEqual(TileModel.objects.count(), tile_count)
        junk_sculpture_label.refresh_from_db()
        self.assertEqual(
            junk_sculpture_label.data[CONCEPT_NAME_DATA_ASSIGNMENT_OBJ_USED_NODE],
            label_source,
        )
        junk_sculpture_type = TileModel.objects.get(
            resourceinstance_id=junk_sculpture_label.resourceinstance_id,
            nodegroup_id=CONCEPT_TYPE_NODEGROUP,
        )
        self.assertIn("facet", str(junk_sculpture_type.data[CONCEPT_TYPE_NODEID]))

        # 8c. Ignore matches the minted URIs to the URI tiles without owl:sameAs
        exported_graph.remove((None, OWL.sameAs, None))
        tile_ids = set(TileModel.objects.values_list("pk", flat=True))
        _, _, response = self._upload_thesaurus_file(
            self._serialize_to_bytes(exported_graph, "xml"),
            "export.xml",
            overwrite_option="ignore",
        )
        self.assertTrue(response["success"], response.get("message"))
        self.assertEqual(
            set(lingo_resources.values_list("pk", flat=True)), resource_ids
        )
        self.assertEqual(set(TileModel.objects.values_list("pk", flat=True)), tile_ids)


class SubjectResolutionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        ViewTests.setUpTestData()

    def test_subjects_resolve_by_same_as_then_legacy_id_then_minted_uri(self):
        concepts = list(
            ResourceInstance.objects.filter(graph_id=CONCEPTS_GRAPH_ID).order_by("name")
        )
        original, minted, duplicate, same_as_only, loaded = concepts
        scheme = ResourceInstance.objects.get(graph_id=SCHEMES_GRAPH_ID)
        # A copy an earlier import made of a published concept holds its
        # public URI as legacy id; the export's owl:sameAs names the original.
        ResourceInstance.objects.filter(pk=duplicate.pk).update(
            legacyid="https://example.org/published"
        )
        ResourceInstance.objects.filter(pk=loaded.pk).update(
            legacyid="https://example.org/loaded"
        )
        TileModel.objects.create(
            resourceinstance=minted,
            nodegroup_id=URI_NODEGROUP,
            data={URI_CONTENT_NODE: "https://example.org/minted"},
        )
        TileModel.objects.create(
            resourceinstance=scheme,
            nodegroup_id=SCHEME_URI_NODEGROUP,
            data={SCHEME_URI_CONTENT_NODE: "https://example.org/scheme"},
        )

        resource_ids_by_subject_uri = find_resource_ids_by_subject_uri(
            [
                "https://example.org/published",
                "https://example.org/loaded",
                "https://example.org/minted",
                "https://example.org/scheme",
                "https://example.org/same-as",
                "https://example.org/same-as-nothing",
                "https://example.org/unknown",
            ],
            same_as_resource_ids_by_subject_uri={
                "https://example.org/published": original.pk,
                "https://example.org/same-as": same_as_only.pk,
                "https://example.org/same-as-nothing": uuid.uuid4(),
            },
        )

        self.assertEqual(
            resource_ids_by_subject_uri,
            {
                "https://example.org/published": original.pk,
                "https://example.org/loaded": loaded.pk,
                "https://example.org/minted": minted.pk,
                "https://example.org/scheme": scheme.pk,
                "https://example.org/same-as": same_as_only.pk,
            },
        )

    def test_a_subject_that_is_the_other_kind_of_resource_is_refused(self):
        # A concept's own export describes that concept as a scheme.
        concept = ResourceInstance.objects.filter(graph_id=CONCEPTS_GRAPH_ID).first()
        resources = [
            {
                "resourceinstanceid": concept.pk,
                "type": "Scheme",
                "legacyid": "https://example.org/branch",
            }
        ]

        for overwrite_option in ("overwrite", "ignore"):
            with (
                self.subTest(overwrite_option),
                self.assertRaisesMessage(
                    ReimportBlockedError, "https://example.org/branch"
                ),
            ):
                prepare_resources_for_reimport(resources, overwrite_option)


class ReimportMatchingTests(SimpleTestCase):
    def test_same_as_names_resources_only_through_arches_uuid_uris(self):
        resource_id = uuid.uuid4()
        graph = Graph()
        for subject, same_as in (
            ("https://example.org/a", ARCHES[str(resource_id)]),
            ("https://example.org/b", ARCHES["not-a-uuid"]),
            ("https://example.org/c", URIRef("https://elsewhere.example/c")),
        ):
            graph.add((URIRef(subject), OWL.sameAs, URIRef(same_as)))

        self.assertEqual(
            find_same_as_resource_ids(graph), {"https://example.org/a": resource_id}
        )

    def test_a_node_the_incoming_tile_leaves_empty_keeps_the_existing_value(self):
        comparate_node, relation_node = "comparate", "relation"
        nodes = [(comparate_node, "resource-instance"), (relation_node, "reference")]
        related_concept_id = str(uuid.uuid4())
        existing_tiledata = {
            comparate_node: [
                {"resourceId": related_concept_id, "resourceXresourceId": "1"}
            ],
            relation_node: [{"uri": "https://example.org/broader-generic"}],
        }

        self.assertTrue(
            tiles_hold_same_imported_values(
                {
                    comparate_node: [{"resourceId": related_concept_id}],
                    relation_node: None,
                },
                existing_tiledata,
                nodes,
            )
        )
        self.assertFalse(
            tiles_hold_same_imported_values(
                {
                    comparate_node: [{"resourceId": related_concept_id}],
                    relation_node: [{"uri": "https://example.org/related"}],
                },
                existing_tiledata,
                nodes,
            )
        )


class SKOSMatchImportTests(TestCase):
    TURTLE = """
        @prefix skos: <http://www.w3.org/2004/02/skos/core#> .
        @prefix dcterms: <http://purl.org/dc/terms/> .
        @prefix ex: <https://example.org/thesaurus/> .
        @prefix aat: <http://vocab.getty.edu/aat/> .

        ex:scheme a skos:ConceptScheme ;
            skos:prefLabel "Scheme"@en .

        ex:concept a skos:Concept ;
            skos:inScheme ex:scheme ;
            skos:prefLabel "Concept"@en ;
            skos:exactMatch aat:300000001 ;
            skos:closeMatch aat:300000002 ;
            skos:broadMatch aat:300000003 ;
            skos:narrowMatch aat:300000004 ;
            skos:relatedMatch aat:300000005 ;
            skos:relatedMatch ex:described-match ;
            skos:relatedMatch [ skos:prefLabel "no URI"@en ] .

        ex:described-match dcterms:identifier "https://example.org/identifier" .
    """

    def test_match_targets_resolve_to_their_uri_or_identifier(self):
        graph = Graph().parse(data=self.TURTLE, format="turtle")

        _, concepts = LingoSKOSReader().extract_concepts_from_skos_for_lingo_import(
            graph
        )

        matches = {
            (
                tile["match_status"]["match_status_ascribed_relation"],
                str(tile["match_status"]["match_status_ascribed_comparate"]),
            )
            for tile in concepts[0]["tile_data"]
            if "match_status" in tile
        }
        self.assertEqual(
            matches,
            {
                ("exactMatch", "http://vocab.getty.edu/aat/300000001"),
                ("closeMatch", "http://vocab.getty.edu/aat/300000002"),
                ("broadMatch", "http://vocab.getty.edu/aat/300000003"),
                ("narrowMatch", "http://vocab.getty.edu/aat/300000004"),
                ("relatedMatch", "http://vocab.getty.edu/aat/300000005"),
                ("relatedMatch", "https://example.org/identifier"),
            },
        )

    def test_identifiers_that_are_not_uris_are_not_read_as_matches(self):
        # Lingo's export gives each concept the number Publish assigned it
        graph = Graph().parse(
            format="turtle",
            data="""
                @prefix skos: <http://www.w3.org/2004/02/skos/core#> .
                @prefix dcterms: <http://purl.org/dc/terms/> .
                @prefix ex: <https://example.org/thesaurus/> .

                ex:scheme a skos:ConceptScheme .
                ex:first skos:inScheme ex:scheme ;
                    dcterms:identifier "1", "https://example.org/rdm/first" ;
                    skos:closeMatch ex:second .
                ex:second skos:inScheme ex:scheme ;
                    dcterms:identifier "2" ;
                    skos:relatedMatch ex:rdm-concept .
                ex:rdm-concept dcterms:identifier
                    '{"id": "6a1d0b4c-5e2f-4d3a-9b8c-7e6f5a4b3c2d", "value": "http://vocab.getty.edu/aat/300000003"}' .
            """,
        )

        _, concepts = LingoSKOSReader().extract_concepts_from_skos_for_lingo_import(
            graph
        )

        matches_by_subject = {
            concept["legacyid"]: {
                (
                    tile["match_status"]["match_status_ascribed_relation"],
                    tile["match_status"]["match_status_ascribed_comparate"],
                )
                for tile in concept["tile_data"]
                if "match_status" in tile
            }
            for concept in concepts
        }
        self.assertEqual(
            matches_by_subject,
            {
                "https://example.org/thesaurus/first": {
                    ("exactMatch", "https://example.org/rdm/first"),
                    ("closeMatch", "https://example.org/thesaurus/second"),
                },
                # RDM exports wrap the matched concept's URI in JSON.
                "https://example.org/thesaurus/second": {
                    ("relatedMatch", "http://vocab.getty.edu/aat/300000003"),
                },
            },
        )


class SKOSLinkedConceptImportTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        ViewTests.setUpTestData()

    def test_links_to_concepts_outside_the_file_point_at_the_existing_concepts(
        self,
    ):
        parent_concept = ResourceInstance.objects.get(name="Concept 1")
        parent_concept.legacyid = "https://example.org/thesaurus/parent"
        parent_concept.save()
        related_concept = ResourceInstance.objects.get(name="Concept 2")
        related_concept.legacyid = "https://example.org/thesaurus/related"
        related_concept.save()
        graph = Graph().parse(
            format="turtle",
            data="""
                @prefix skos: <http://www.w3.org/2004/02/skos/core#> .
                @prefix ex: <https://example.org/thesaurus/> .

                ex:scheme a skos:ConceptScheme .
                ex:child skos:inScheme ex:scheme ;
                    skos:broader ex:parent ;
                    skos:related ex:related .
            """,
        )

        reader = LingoSKOSReader()
        reader.extract_concepts_from_skos_for_lingo_import(graph)

        [child] = reader.concepts
        child_tile_data = json.dumps(child["tile_data"], default=str)
        self.assertIn(str(parent_concept.pk), child_tile_data)
        self.assertIn(str(related_concept.pk), child_tile_data)


class SKOSRelationshipImportTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        ViewTests.setUpTestData()
        cls.parent, cls.child = ResourceInstance.objects.filter(
            name__in=["Concept 1", "Concept 5"]
        ).order_by("name")
        for concept, name in ((cls.parent, "parent"), (cls.child, "child")):
            concept.legacyid = f"https://example.org/thesaurus/{name}"
            concept.save()

    def _relationships_to_save(self, statements, overwrite_option="ignore"):
        """Return {(concept, node alias, related concept, has a type)} and the
        importer, for a file that adds the concepts "new" and "newer"."""
        graph = Graph().parse(
            format="turtle",
            data=f"""
                @prefix skos: <http://www.w3.org/2004/02/skos/core#> .
                @prefix gvp: <http://vocab.getty.edu/ontology#> .
                @prefix ex: <https://example.org/thesaurus/> .

                ex:scheme a skos:ConceptScheme .
                ex:parent skos:inScheme ex:scheme .
                ex:child skos:inScheme ex:scheme .
                ex:new skos:inScheme ex:scheme .
                ex:newer skos:inScheme ex:scheme .
                {statements}
            """,
        )
        importer = LingoResourceImporter(userid=1, overwrite_option=overwrite_option)
        reader = LingoSKOSReader()
        importer.schemes, importer.concepts = (
            reader.extract_concepts_from_skos_for_lingo_import(graph)
        )
        importer.import_report = reader.import_report
        names = {
            str(concept["resourceinstanceid"]): concept["legacyid"].rsplit("/", 1)[-1]
            for concept in importer.concepts
        }
        importer._prepare_skos_reimport()
        relationships = [
            (
                names[str(concept["resourceinstanceid"])],
                nodegroup_alias,
                names[node_values[node_alias]["resourceId"]],
                "relation_status_ascribed_relation" in node_values,
            )
            for concept in importer.concepts
            for mock_tile in concept["tile_data"]
            for nodegroup_alias, node_values in mock_tile.items()
            for node_alias in (
                "classification_status_ascribed_classification",
                "relation_status_ascribed_comparate",
            )
            if node_alias in node_values
        ]
        return sorted(relationships), importer

    def test_associative_relationships_are_saved_on_both_concepts(self):
        practiced_by = "gvp:aat2285_practiced-studied_by"
        for concept, related_concept, predicate, has_type in (
            ("new", "newer", "skos:related", False),
            ("new", "newer", practiced_by, True),
            ("new", "parent", "skos:related", False),
            ("parent", "new", "skos:related", False),
            ("parent", "new", practiced_by, True),
            ("parent", "new", "gvp:aat9999_not-in-lingo", False),
            ("parent", "child", "skos:related", False),
        ):
            for overwrite_option in ("overwrite", "ignore"):
                with self.subTest(
                    f"{concept} {predicate} {related_concept}, {overwrite_option}"
                ):
                    relationships, _importer = self._relationships_to_save(
                        f"ex:{concept} {predicate} ex:{related_concept} .",
                        overwrite_option,
                    )

                    self.assertEqual(
                        relationships,
                        sorted(
                            [
                                (concept, "relation_status", related_concept, has_type),
                                (related_concept, "relation_status", concept, has_type),
                            ]
                        ),
                    )

    def test_a_concept_that_relates_back_gets_no_counterpart(self):
        relationships, _importer = self._relationships_to_save(
            "ex:new gvp:aat2285_practiced-studied_by ex:newer . "
            "ex:newer skos:related ex:new ."
        )

        self.assertEqual(
            relationships,
            [
                ("new", "relation_status", "newer", True),
                ("newer", "relation_status", "new", False),
            ],
        )

    def test_ignore_adds_only_the_hierarchical_relationships_lingo_lacks(self):
        for statements in (
            "ex:parent skos:broader ex:new . ex:child skos:broader ex:parent .",
            "ex:new skos:narrower ex:parent . ex:parent skos:narrower ex:child .",
        ):
            with self.subTest(statements):
                relationships, importer = self._relationships_to_save(statements)

                self.assertEqual(
                    relationships, [("parent", "classification_status", "new", False)]
                )
                # An import that places its concepts in a lifecycle state must
                # not move this one, which the load did not create
                self.assertNotIn(str(self.parent.pk), importer._loaded_resource_ids())

    def test_relationships_on_a_concept_closed_for_editing_are_reported(self):
        ResourceInstance.objects.filter(pk=self.parent.pk).update(
            resource_instance_lifecycle_state_id=RETIRED_STATE_ID
        )
        for overwrite_option in ("overwrite", "ignore"):
            with self.subTest(overwrite_option):
                relationships, importer = self._relationships_to_save(
                    "ex:parent skos:related ex:new .", overwrite_option
                )

                self.assertEqual(
                    relationships, [("new", "relation_status", "parent", False)]
                )
                self.assertEqual(importer.import_report.unsaved_relationship_count, 1)


class SKOSConceptTypeTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        ViewTests.setUpTestData()
        cls.type_item_ids_by_label = {
            item.list_item_values.get(valuetype_id="prefLabel").value: str(item.id)
            for item in ListItem.objects.filter(list_id=CONCEPT_TYPE_LIST_ID)
        }

    def test_dcterms_type_sets_the_concept_type_on_import(self):
        graph = Graph().parse(
            format="turtle",
            data="""
                @prefix skos: <http://www.w3.org/2004/02/skos/core#> .
                @prefix dcterms: <http://purl.org/dc/terms/> .
                @prefix ex: <https://example.org/thesaurus/> .

                ex:scheme a skos:ConceptScheme .
                ex:guide-term skos:inScheme ex:scheme ;
                    dcterms:type <http://vocab.getty.edu/aat/300386700> .
                ex:facet skos:inScheme ex:scheme ;
                    dcterms:type <http://vocab.getty.edu/ontology#Facet> .
                ex:unrecognized skos:inScheme ex:scheme ;
                    dcterms:type <https://example.org/not-a-term-type> .
                ex:untyped skos:inScheme ex:scheme .
            """,
        )

        reader = LingoSKOSReader()
        _, concepts = reader.extract_concepts_from_skos_for_lingo_import(graph)

        types_by_subject = {
            concept["legacyid"]: tile["type"]["type"]
            for concept in concepts
            for tile in concept["tile_data"]
            if "type" in tile
        }
        self.assertEqual(
            types_by_subject,
            {
                "https://example.org/thesaurus/guide-term": (
                    self.type_item_ids_by_label["guide term"]
                ),
                "https://example.org/thesaurus/facet": (
                    self.type_item_ids_by_label["facet"]
                ),
                "https://example.org/thesaurus/unrecognized": "concept",
                "https://example.org/thesaurus/untyped": "concept",
            },
        )
        self.assertEqual(
            {concept["legacyid"] for concept in concepts if concept["has_stated_type"]},
            {
                "https://example.org/thesaurus/guide-term",
                "https://example.org/thesaurus/facet",
            },
        )
        self.assertIn(
            "1 dcterms:type statement naming a term type that is not in the term "
            "types list (https://example.org/not-a-term-type)",
            reader.import_report.summary(),
        )

    def test_only_non_default_concept_types_are_exported(self):
        reference_datatype = DataTypeFactory().get_instance("reference")
        concept_ids_by_type_label = {
            "guide term": ResourceInstance.objects.get(name="Concept 1").pk,
            "concept": ResourceInstance.objects.get(name="Concept 2").pk,
        }
        for type_label, concept_id in concept_ids_by_type_label.items():
            TileModel.objects.create(
                resourceinstance_id=concept_id,
                nodegroup_id=CONCEPT_TYPE_NODEGROUP,
                data={
                    CONCEPT_TYPE_NODEID: reference_datatype.transform_value_for_tile(
                        type_label, controlledList=CONCEPT_TYPE_LIST_ID
                    )
                },
            )

        concepts = ResourceTileTree.get_tiles(
            graph_slug="concept", resource_ids=concept_ids_by_type_label.values()
        )
        rdf_graph = SKOSWriter().write_skos_from_triples(
            {},
            {
                concept.resourceinstanceid: build_triples_for_resource(concept)
                for concept in concepts
            },
        )

        self.assertEqual(
            set(rdf_graph.subject_objects(DCTERMS.type)),
            {
                (
                    subject_uri_for(concept_ids_by_type_label["guide term"]),
                    URIRef(GUIDE_TERM_URI),
                )
            },
        )


class ImportCeleryThresholdTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.moduleid = ETLModule.objects.get(slug="migrate-to-lingo").pk

    @override_settings(LINGO_IMPORT_CELERY_BYTE_SIZE_LIMIT=10)
    @patch(
        "arches_lingo.etl_modules.migrate_to_lingo.task_management.check_if_celery_available",
        return_value=False,
    )
    def test_import_over_the_limit_without_celery_names_the_setting(
        self, mock_celery_available
    ):
        content = b'<?xml version="1.0"?><rdf:RDF/>'
        load_event = LoadEvent.objects.create(
            user_id=1, etl_module_id=self.moduleid, status="running"
        )
        request = HttpRequest()
        request.method = "POST"
        request.user = User.objects.get(username="admin")
        request.POST["load_id"] = str(load_event.loadid)
        request.POST["module"] = str(self.moduleid)
        request.FILES = {
            "file": InMemoryUploadedFile(
                file=BytesIO(content),
                field_name="file",
                name="thesaurus.xml",
                content_type="application/xml",
                size=len(content),
                charset=None,
            )
        }

        with self.assertLogs(
            "arches_lingo.etl_modules.migrate_to_lingo", level="ERROR"
        ):
            response = LingoResourceImporter(request=request).write(request=request)

        self.assertFalse(response["success"])
        self.assertIn("LINGO_IMPORT_CELERY_BYTE_SIZE_LIMIT", response["message"])
        self.assertEqual(response["http_status"], HTTPStatus.SERVICE_UNAVAILABLE)


class LoadReversalDispatchTests(TestCase):
    """Undo has to reach Lingo's reversal, which Arches' own task bypasses."""

    @classmethod
    def setUpTestData(cls):
        ImportTests.register_etl_module()

    def setUp(self):
        self.loadid = str(uuid.uuid4())
        self.importer = LingoResourceImporter(loadid=self.loadid, userid=1)
        self.request = HttpRequest()
        self.request.method = "POST"
        self.request.user = User.objects.get(username="admin")

    @patch("arches_lingo.tasks.reverse_load_restoring_replaced_tiles")
    @patch("arches_lingo.etl_modules.migrate_to_lingo.tasks.reverse_lingo_load_task")
    @patch(
        "arches_lingo.etl_modules.migrate_to_lingo.task_management.check_if_celery_available",
        return_value=True,
    )
    def test_undo_with_celery_runs_lingos_reversal_in_a_lingo_task(
        self, mock_celery_available, mock_reverse_task, mock_reversal
    ):
        response = self.importer.reverse(self.request)

        self.assertTrue(response["success"])
        mock_reverse_task.apply_async.assert_called_once_with([self.loadid, 1])
        reverse_lingo_load_task(self.loadid, 1)
        mock_reversal.assert_called_once_with(self.loadid)

    @patch("arches_lingo.tasks.notify_completion")
    @patch(
        "arches_lingo.tasks.reverse_load_restoring_replaced_tiles",
        side_effect=LoadReversalError("could not undo"),
    )
    def test_a_failed_undo_in_celery_notifies_the_user(
        self, mock_reversal, mock_notify_completion
    ):
        with self.assertLogs("arches_lingo.tasks", level="ERROR"):
            reverse_lingo_load_task(self.loadid, 1)

        message, user = mock_notify_completion.call_args.args
        self.assertEqual(message, "Import not undone: could not undo")
        self.assertEqual(user.pk, 1)

    @patch(
        "arches_lingo.etl_modules.migrate_to_lingo.reverse_load_restoring_replaced_tiles",
        side_effect=LoadReversalError("could not undo"),
    )
    @patch(
        "arches_lingo.etl_modules.migrate_to_lingo.task_management.check_if_celery_available",
        return_value=False,
    )
    def test_a_failed_undo_is_reported(self, mock_celery_available, mock_reversal):
        with self.assertLogs(
            "arches_lingo.etl_modules.migrate_to_lingo", level="ERROR"
        ):
            response = self.importer.reverse(self.request)

        self.assertEqual(
            response,
            {
                "success": False,
                "data": {"title": "Import not undone", "message": "could not undo"},
            },
        )

    def test_tiles_of_a_resource_deleted_since_the_load_are_not_restored(self):
        EditLog.objects.create(
            resourceinstanceid=str(uuid.uuid4()),
            nodegroupid=str(uuid.uuid4()),
            tileinstanceid=str(uuid.uuid4()),
            edittype="tile delete",
            oldvalue={},
            transactionid=self.loadid,
        )

        self.assertEqual(restore_tiles_deleted_by_load(self.loadid), [])


class SKOSImportReportTests(TestCase):
    TURTLE = """
        @prefix skos: <http://www.w3.org/2004/02/skos/core#> .
        @prefix dcterms: <http://purl.org/dc/terms/> .
        @prefix owl: <http://www.w3.org/2002/07/owl#> .
        @prefix ex: <https://example.org/thesaurus/> .

        ex:scheme a skos:ConceptScheme ;
            skos:prefLabel "Scheme"@en ;
            dcterms:creator "An editor" .

        ex:concept a skos:Concept ;
            skos:inScheme ex:scheme ;
            skos:prefLabel "Concept"@en ;
            dcterms:source "A book", "Another book" ;
            <https://other.example/vocabulary#rank> "1" ;
            owl:sameAs <https://example.org/elsewhere> ;
            skos:closeMatch <http://vocab.getty.edu/aat/300000001> ;
            skos:relatedMatch [ skos:prefLabel "no URI"@en ] .

        ex:stray a skos:Concept ;
            skos:prefLabel "Stray"@en .

        ex:collection a skos:Collection ;
            skos:member ex:concept, ex:stray .
    """

    def test_reader_reports_what_it_could_not_import(self):
        reader = LingoSKOSReader()
        reader.extract_concepts_from_skos_for_lingo_import(
            Graph().parse(data=self.TURTLE, format="turtle")
        )

        self.assertEqual(
            reader.import_report.as_dict(),
            {
                "collection_count": 1,
                "collection_member_count": 2,
                "concepts_outside_schemes_count": 1,
                "unresolved_match_count": 1,
                "skipped_predicate_counts": {
                    "dcterms:creator": 1,
                    "dcterms:source": 2,
                    "https://other.example/vocabulary#rank": 1,
                },
                "unrecognized_concept_type_counts": {},
                "retired_concept_count": 0,
                "unsaved_relationship_count": 0,
            },
        )

    def test_summary_names_the_most_common_properties_and_counts_the_rest(self):
        report = SkosImportReport(
            skipped_predicate_counts=Counter(
                {f"ex:property{number}": number for number in range(1, 8)}
            )
        )

        summary = report.summary()

        self.assertTrue(summary.startswith("Not imported: 7 ex:property7 statements"))
        self.assertNotIn("ex:property2", summary)
        self.assertIn("3 statements with other unsupported properties", summary)
        self.assertIsNone(SkosImportReport().summary())

    def test_completed_import_notification_lists_what_was_not_imported(self):
        load_event = LoadEvent.objects.create(
            user_id=1,
            etl_module=ETLModule.objects.get(slug="migrate-to-lingo"),
            status="completed",
            load_details={"operation": "Lingo Thesaurus Import"},
        )
        importer = LingoResourceImporter(loadid=load_event.loadid, userid=1)
        importer.thesaurus_name = "Heritage"
        importer.import_report = SkosImportReport(collection_count=115)

        importer._finalize_import()

        latest_notification = (
            UserXNotification.objects.filter(recipient_id=1)
            .order_by("-notif__created")
            .first()
            .notif
        )
        self.assertEqual(
            latest_notification.message,
            "Heritage import completed. Not imported: "
            "115 skos:Collection resources.",
        )
        load_event.refresh_from_db()
        self.assertEqual(
            load_event.load_details["not_imported"]["collection_count"], 115
        )


class ExportTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        ViewTests.setUpTestData()
        cls.moduleid = ETLModule.objects.get(slug="export-lingo-resources").pk
        cls.test_scheme = ResourceInstance.objects.get(name="Test Scheme")
        cls.test_concept = ResourceInstance.objects.get(name="Concept 1")
        cls.tempfile_dir = os.path.join(PROJECT_TEST_ROOT, "data/archestemp")

    def tearDown(self):
        if hasattr(self, "file_path") and os.path.exists(self.file_path):
            os.remove(self.file_path)
        return super().tearDown()

    def test_export_full_hierarchy_to_skos(self):
        self.client.login(username="admin", password="admin")
        request = HttpRequest()
        request.method = "POST"
        request.user = User.objects.get(username="admin")
        request.POST["module"] = str(self.moduleid)
        request.POST["action"] = "start"
        request.POST["resourceid"] = str(self.test_scheme.pk)
        request.POST["format"] = "xml"

        exporter = LingoResourceExporter(request=request)
        response = exporter.start(request=request)
        self.assertTrue(response["success"])
        load_details = json.loads(json.loads(response["data"]["load_details"]))
        self.assertIn("scheme_name", load_details)
        file_details = load_details["file"]
        self.assertIn("name", file_details)
        self.assertIn("fileid", file_details)
        self.file_path = os.path.join(self.tempfile_dir, file_details["name"])
        self.assertTrue(os.path.exists(self.file_path))

    def test_export_partial_hierarchy_to_skos(self):
        self.client.login(username="admin", password="admin")
        request = HttpRequest()
        request.method = "POST"
        request.user = User.objects.get(username="admin")
        request.POST["module"] = str(self.moduleid)
        request.POST["action"] = "start"
        request.POST["resourceid"] = str(self.test_concept.pk)
        request.POST["format"] = "xml"
        request.POST["export_option"] = "partial"

        exporter = LingoResourceExporter(request=request)
        response = exporter.start(request=request)
        self.assertTrue(response["success"])
        load_details = json.loads(json.loads(response["data"]["load_details"]))
        self.assertIn("scheme_name", load_details)
        file_details = load_details["file"]
        self.assertIn("name", file_details)
        self.assertIn("fileid", file_details)
        self.file_path = os.path.join(self.tempfile_dir, file_details["name"])
        self.assertTrue(os.path.exists(self.file_path))

    def _run_export(self, resourceid, format, export_option=None):
        """Helper that builds a request, runs the export, and returns the response."""
        parameters = {"resourceid": str(resourceid)}
        if export_option:
            parameters["export_option"] = export_option
        return self._start_export(parameters, format)

    def _start_export(self, scope_parameters, format):
        request = HttpRequest()
        request.method = "POST"
        request.user = User.objects.get(username="admin")
        request.POST["module"] = str(self.moduleid)
        request.POST["action"] = "start"
        request.POST["format"] = format
        for parameter_name, parameter_value in scope_parameters.items():
            request.POST[parameter_name] = parameter_value

        exporter = LingoResourceExporter(request=request)
        return exporter.start(request=request)

    def _create_concept_set(self, owner, concept_ids):
        concept_set = ConceptSet.objects.create(user=owner, name="Pottery Set")
        for concept_id in concept_ids:
            ConceptSetMember.objects.create(
                concept_set=concept_set, concept_id=concept_id
            )
        return concept_set

    def _assert_successful_export(self, response):
        """Assert that an export response is successful and a file was produced."""
        self.assertTrue(response["success"])
        load_details = json.loads(json.loads(response["data"]["load_details"]))
        self.assertIn("scheme_name", load_details)
        file_details = load_details["file"]
        self.assertIn("name", file_details)
        self.assertIn("fileid", file_details)
        self.file_path = os.path.join(self.tempfile_dir, file_details["name"])
        self.assertTrue(os.path.exists(self.file_path))
        return file_details

    # --- RDF/XML ---

    def test_export_full_hierarchy_to_rdf(self):
        response = self._run_export(self.test_scheme.pk, "rdf")
        file_details = self._assert_successful_export(response)
        self.assertTrue(file_details["name"].endswith(".zip"))

    def test_export_partial_hierarchy_to_rdf(self):
        response = self._run_export(
            self.test_concept.pk, "rdf", export_option="partial"
        )
        file_details = self._assert_successful_export(response)
        self.assertTrue(file_details["name"].endswith(".zip"))

    # --- CSV ---

    def test_export_full_hierarchy_to_csv(self):
        response = self._run_export(self.test_scheme.pk, "csv")
        file_details = self._assert_successful_export(response)
        self.assertTrue(file_details["name"].endswith(".zip"))

        # Scheme and concept graphs share card names (e.g. "Label"), so their
        # CSVs must be namespaced under separate folders to avoid ZIP entries
        # with duplicate names that clobber one another on extraction.
        with zipfile.ZipFile(self.file_path) as exported_zip:
            entry_names = exported_zip.namelist()
        self.assertEqual(len(entry_names), len(set(entry_names)))
        self.assertTrue(any(name.startswith("scheme/") for name in entry_names))
        self.assertTrue(any(name.startswith("concept/") for name in entry_names))
        self.assertIn("scheme/Label.csv", entry_names)
        self.assertIn("concept/Label.csv", entry_names)

    def test_export_partial_hierarchy_to_csv(self):
        response = self._run_export(
            self.test_concept.pk, "csv", export_option="partial"
        )
        file_details = self._assert_successful_export(response)
        self.assertTrue(file_details["name"].endswith(".zip"))

        # A partial hierarchy is rooted at a concept, so only concept CSVs are
        # produced, all namespaced under the "concept/" folder.
        with zipfile.ZipFile(self.file_path) as exported_zip:
            entry_names = exported_zip.namelist()
        self.assertEqual(len(entry_names), len(set(entry_names)))
        self.assertTrue(entry_names)
        self.assertTrue(all(name.startswith("concept/") for name in entry_names))

    # --- JSON-LD ---

    @patch(
        "arches_lingo.etl_modules.lingo_resource_exporter.JsonLdWriter.build_json",
        return_value={"@context": "mock", "@graph": []},
    )
    def test_export_full_hierarchy_to_jsonld(self, mock_build):
        response = self._run_export(self.test_scheme.pk, "jsonld")
        file_details = self._assert_successful_export(response)
        self.assertTrue(file_details["name"].endswith(".zip"))
        self.assertTrue(mock_build.called)

    @patch(
        "arches_lingo.etl_modules.lingo_resource_exporter.JsonLdWriter.build_json",
        return_value={"@context": "mock", "@graph": []},
    )
    def test_export_partial_hierarchy_to_jsonld(self, mock_build):
        response = self._run_export(
            self.test_concept.pk, "jsonld", export_option="partial"
        )
        file_details = self._assert_successful_export(response)
        self.assertTrue(file_details["name"].endswith(".zip"))
        self.assertTrue(mock_build.called)

    # --- Turtle ---

    def test_export_full_hierarchy_to_turtle(self):
        response = self._run_export(self.test_scheme.pk, "ttl")
        file_details = self._assert_successful_export(response)
        self.assertTrue(file_details["name"].endswith(".zip"))

        # Verify the ZIP contains a .ttl file with SKOS content
        with zipfile.ZipFile(self.file_path) as exported_zip:
            entry_names = exported_zip.namelist()
            ttl_files = [name for name in entry_names if name.endswith(".ttl")]
            self.assertEqual(len(ttl_files), 1)

    # --- N-Triples ---

    def test_export_full_hierarchy_to_ntriples(self):
        response = self._run_export(self.test_scheme.pk, "nt")
        file_details = self._assert_successful_export(response)
        self.assertTrue(file_details["name"].endswith(".zip"))

        # Verify the ZIP contains a .nt file with SKOS content
        with zipfile.ZipFile(self.file_path) as exported_zip:
            entry_names = exported_zip.namelist()
            nt_files = [name for name in entry_names if name.endswith(".nt")]
            self.assertEqual(len(nt_files), 1)

    # --- Error handling ---

    def test_export_unsupported_format(self):
        response = self._run_export(self.test_scheme.pk, "unsupported_format")
        self.assertFalse(response["success"])

    @patch.object(
        LingoResourceExporter, "run_export_task", side_effect=ValueError("boom")
    )
    def test_unexpected_export_failure_returns_a_readable_error(self, mock_run_export):
        with self.assertLogs(
            "arches_lingo.etl_modules.lingo_resource_exporter", level="ERROR"
        ):
            response = self._run_export(self.test_scheme.pk, "xml")

        self.assertEqual(
            response,
            {
                "success": False,
                "message": "An unexpected error occurred during export.",
                "http_status": HTTPStatus.INTERNAL_SERVER_ERROR,
            },
        )
        self.assertEqual(LoadEvent.objects.latest("load_start_time").status, "failed")

    def test_export_failure_sends_notification(self):
        admin_user = User.objects.get(username="admin")
        notifications_before = UserXNotification.objects.filter(
            recipient=admin_user
        ).count()

        response = self._run_export(self.test_scheme.pk, "unsupported_format")

        self.assertFalse(response["success"])
        notifications_after = UserXNotification.objects.filter(
            recipient=admin_user
        ).count()
        self.assertGreater(notifications_after, notifications_before)

    # --- Naming ---

    def test_export_is_named_after_the_label_shown_to_the_user(self):
        # A merge can leave the stored resource name pointing at any label.
        ResourceInstance.objects.filter(pk=self.test_concept.pk).update(
            name={"en": "Stale stored name"}
        )
        prefLabel_reference = DataTypeFactory().get_instance("reference")
        TileModel.objects.create(
            resourceinstance=self.test_concept,
            nodegroup_id=CONCEPT_NAME_NODEGROUP,
            data={
                CONCEPT_NAME_CONTENT_NODE: "Concepto 1",
                CONCEPT_NAME_TYPE_NODE: prefLabel_reference.transform_value_for_tile(
                    "prefLabel", controlledList=LABEL_LIST_ID
                ),
                CONCEPT_NAME_LANGUAGE_NODE: "es",
            },
        )

        response = self._run_export(self.test_concept.pk, "ttl", "partial")
        file_details = self._assert_successful_export(response)
        load_details = json.loads(json.loads(response["data"]["load_details"]))
        self.assertEqual(load_details["scheme_name"], "Concept 1")
        self.assertTrue(file_details["name"].startswith("Concept_1_"))
        latest_notification = (
            UserXNotification.objects.filter(recipient__username="admin")
            .order_by("-notif__created")
            .first()
        )
        self.assertEqual(
            latest_notification.notif.message, "Concept 1 export completed"
        )
        os.remove(self.file_path)

        with translation.override("es"):
            response = self._run_export(self.test_concept.pk, "ttl", "partial")
        file_details = self._assert_successful_export(response)
        self.assertTrue(file_details["name"].startswith("Concepto_1_"))

    def test_display_label_skips_incomplete_label_tiles(self):
        unlabelled_concept = ResourceInstance.objects.create(
            graph_id=CONCEPTS_GRAPH_ID, name="Unlabelled"
        )
        TileModel.objects.create(
            resourceinstance=unlabelled_concept,
            nodegroup_id=CONCEPT_NAME_NODEGROUP,
            data={
                CONCEPT_NAME_CONTENT_NODE: "No label type",
                CONCEPT_NAME_TYPE_NODE: None,
                CONCEPT_NAME_LANGUAGE_NODE: "en",
            },
        )

        self.assertEqual(get_display_label(unlabelled_concept.pk), "")

    @override_settings(LINGO_CELERY_CONCEPT_COUNT_THRESHOLD=0)
    @patch(
        "arches_lingo.etl_modules.lingo_resource_exporter.task_management.check_if_celery_available",
        return_value=False,
    )
    def test_export_over_the_threshold_without_celery_names_the_setting(
        self, mock_celery_available
    ):
        with self.assertLogs(
            "arches_lingo.etl_modules.lingo_resource_exporter", level="ERROR"
        ):
            response = self._run_export(self.test_scheme.pk, "ttl")

        self.assertFalse(response["success"])
        self.assertIn("LINGO_CELERY_CONCEPT_COUNT_THRESHOLD", response["message"])
        self.assertEqual(response["http_status"], HTTPStatus.SERVICE_UNAVAILABLE)

    def test_export_of_an_unknown_resource_is_not_found(self):
        with self.assertLogs(
            "arches_lingo.etl_modules.lingo_resource_exporter", level="ERROR"
        ):
            response = self._run_export(uuid.uuid4(), "ttl")

        self.assertFalse(response["success"])
        self.assertEqual(response["http_status"], HTTPStatus.NOT_FOUND)

    @override_settings(LINGO_CELERY_CONCEPT_COUNT_THRESHOLD=0)
    @patch("arches_lingo.tasks.export_lingo_resources_task.apply_async")
    @patch(
        "arches_lingo.etl_modules.lingo_resource_exporter.task_management.check_if_celery_available",
        return_value=True,
    )
    def test_background_export_runs_in_the_users_language(
        self, mock_celery_available, mock_apply_async
    ):
        mock_apply_async.return_value.task_id = str(uuid.uuid4())
        with translation.override("es"):
            response = self._run_export(self.test_scheme.pk, "ttl")
        self.assertEqual(response["data"], DELEGATED_TO_CELERY)
        self.assertEqual(response["status"], EXPORT_STATUS_QUEUED)
        task_kwargs = mock_apply_async.call_args.kwargs["kwargs"]
        self.assertEqual(task_kwargs, {"language": "es"})

        load_event = LoadEvent.objects.latest("load_start_time")
        languages_seen = []
        with patch.object(
            LingoResourceExporter,
            "run_export_task",
            side_effect=lambda *args: languages_seen.append(translation.get_language()),
        ):
            export_lingo_resources_task(
                str(load_event.loadid),
                load_event.user_id,
                {"resourceid": str(self.test_scheme.pk)},
                format="ttl",
                **task_kwargs,
            )
        self.assertEqual(languages_seen, ["es"])

    def test_concept_set_exports_its_members_and_their_schemes_as_skos(self):
        concept_set = self._create_concept_set(
            User.objects.get(username="admin"), [self.test_concept.pk]
        )

        response = self._start_export({"concept_set_id": str(concept_set.pk)}, "ttl")

        file_details = self._assert_successful_export(response)
        self.assertTrue(file_details["name"].startswith("Pottery_Set_"))
        with zipfile.ZipFile(self.file_path) as exported_zip:
            exported_graph = Graph().parse(
                data=exported_zip.read("Pottery_Set.ttl"), format="turtle"
            )
        uri_map = build_resource_uri_map([self.test_concept.pk, self.test_scheme.pk])
        self.assertEqual(
            list(exported_graph.subjects(RDF.type, SKOS.Concept)),
            [subject_uri_for(self.test_concept.pk, uri_map)],
        )
        self.assertEqual(
            list(exported_graph.subjects(RDF.type, SKOS.ConceptScheme)),
            [subject_uri_for(self.test_scheme.pk, uri_map)],
        )

    @patch(
        "arches_lingo.etl_modules.lingo_resource_exporter.JsonLdWriter.build_json",
        return_value={"@context": "mock", "@graph": []},
    )
    def test_search_results_export_holds_only_the_matching_concepts(self, mock_build):
        query = {"facet": "scheme", "value": str(self.test_scheme.pk)}
        matching_concept_ids = {
            str(concept_id) for concept_id in AdvancedSearchEvaluator().evaluate(query)
        }

        response = self._start_export({"query": json.dumps(query)}, "jsonld")

        self._assert_successful_export(response)
        exported_ids = {
            call.kwargs["resourceinstanceids"][0] for call in mock_build.call_args_list
        }
        self.assertTrue(matching_concept_ids)
        self.assertEqual(exported_ids, matching_concept_ids)

    def test_export_scope_errors_fail_without_exporting(self):
        someone_elses_set = self._create_concept_set(
            User.objects.create_user(username="set_owner", password="x"),
            [self.test_concept.pk],
        )
        admin_user = User.objects.get(username="admin")
        empty_set = self._create_concept_set(admin_user, [])
        own_set = self._create_concept_set(admin_user, [self.test_concept.pk])
        invalid_exports = {
            "someone else's set": (
                {"concept_set_id": str(someone_elses_set.pk)},
                "ttl",
                HTTPStatus.NOT_FOUND,
            ),
            "empty set": (
                {"concept_set_id": str(empty_set.pk)},
                "ttl",
                HTTPStatus.BAD_REQUEST,
            ),
            "empty query": (
                {"query": json.dumps({"operator": "and", "conditions": []})},
                "ttl",
                HTTPStatus.BAD_REQUEST,
            ),
            "unreadable query": (
                {"query": "not json"},
                "ttl",
                HTTPStatus.BAD_REQUEST,
            ),
            "two scopes": (
                {
                    "resourceid": str(self.test_scheme.pk),
                    "concept_set_id": str(empty_set.pk),
                },
                "ttl",
                HTTPStatus.BAD_REQUEST,
            ),
            "unsupported format": (
                {"concept_set_id": str(own_set.pk)},
                "unsupported_format",
                HTTPStatus.BAD_REQUEST,
            ),
            "unsupported format for a scheme": (
                {"resourceid": str(self.test_scheme.pk)},
                "unsupported_format",
                HTTPStatus.BAD_REQUEST,
            ),
        }
        for description, (
            scope_parameters,
            format,
            expected_http_status,
        ) in invalid_exports.items():
            with (
                self.subTest(description),
                self.assertLogs(
                    "arches_lingo.etl_modules.lingo_resource_exporter", level="ERROR"
                ),
            ):
                response = self._start_export(scope_parameters, format)
                self.assertFalse(response["success"])
                self.assertEqual(response["http_status"], expected_http_status)

    @override_settings(LINGO_CELERY_CONCEPT_COUNT_THRESHOLD=0)
    @patch("arches_lingo.tasks.export_lingo_resources_task.apply_async")
    @patch(
        "arches_lingo.etl_modules.lingo_resource_exporter.task_management.check_if_celery_available",
        return_value=True,
    )
    def test_large_concept_set_export_runs_in_the_background_while_the_set_exists(
        self, mock_celery_available, mock_apply_async
    ):
        mock_apply_async.return_value.task_id = str(uuid.uuid4())
        concept_set = self._create_concept_set(
            User.objects.get(username="admin"), [self.test_concept.pk]
        )
        export_scope = {"concept_set_id": str(concept_set.pk)}

        response = self._start_export(export_scope, "ttl")

        self.assertEqual(response["status"], EXPORT_STATUS_QUEUED)
        task_args = mock_apply_async.call_args.kwargs["args"]
        self.assertEqual(task_args[2], export_scope)

        concept_set.delete()
        with self.assertLogs(
            "arches_lingo.etl_modules.lingo_resource_exporter", level="ERROR"
        ):
            export_lingo_resources_task(*task_args)
        load_event = LoadEvent.objects.get(loadid=task_args[0])
        self.assertEqual(load_event.status, "failed")
        self.assertEqual(load_event.error_message, "That concept set was not found.")

    def test_concept_count_matches_the_exported_concepts(self):
        exporter = LingoResourceExporter()
        exporter.load_event = LoadEvent()
        for resource in (self.test_scheme, self.test_concept):
            with self.subTest(resource=resource.name):
                _scheme_ids, concept_ids = exporter._get_resource_ids_for_export(
                    str(resource.pk)
                )
                self.assertGreater(len(concept_ids), 0)
                self.assertEqual(
                    exporter._count_concepts_for_export(str(resource.pk)),
                    len(concept_ids),
                )

    @patch(
        "arches_lingo.etl_modules.lingo_resource_exporter.LingoResourceExporter.run_export_task"
    )
    def test_missing_resource_fails_once_without_exporting(self, mock_run_export):
        admin_user = User.objects.get(username="admin")
        notifications_before = UserXNotification.objects.filter(
            recipient=admin_user
        ).count()

        response = self._run_export(uuid.uuid4(), "ttl")

        self.assertFalse(response["success"])
        mock_run_export.assert_not_called()
        notifications_after = UserXNotification.objects.filter(
            recipient=admin_user
        ).count()
        self.assertEqual(notifications_after, notifications_before + 1)
        self.assertEqual(LoadEvent.objects.latest("load_start_time").status, "failed")


class ImportFileErrorTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        ImportTests.register_etl_module()
        cls.moduleid = ETLModule.objects.get(slug="migrate-to-lingo").pk

    def test_malformed_upload_returns_a_readable_bad_request(self):
        load_event = LoadEvent.objects.create(
            user_id=1, etl_module_id=self.moduleid, status="running"
        )
        self.client.login(username="admin", password="admin")
        truncated_file = SimpleUploadedFile(
            "truncated.xml", b'<?xml version="1.0"?><rdf:RDF><skos:Concept'
        )

        with self.assertLogs(
            "arches_lingo.etl_modules.migrate_to_lingo", level="ERROR"
        ):
            response = self.client.post(
                reverse("etl_manager"),
                {
                    "action": "write",
                    "module": str(self.moduleid),
                    "load_id": str(load_event.loadid),
                    "file": truncated_file,
                },
            )

        self.assertEqual(response.status_code, HTTPStatus.BAD_REQUEST)
        self.assertIn("truncated.xml could not be read", response.json()["message"])
        load_event.refresh_from_db()
        self.assertEqual(load_event.status, "failed")


class SKOSPredicateTests(TestCase):
    def write_statement(self, predicate_reference, statement_object):
        return SKOSWriter().write_skos_from_triples(
            {},
            {
                uuid.uuid4(): [
                    {"predicate": [predicate_reference], "object": statement_object}
                ]
            },
        )

    def make_type_reference(self, uri, list_id, labels_by_language):
        return Reference(
            uri=uri,
            list_id=list_id,
            labels=[
                ReferenceLabel(
                    id=uuid.uuid4(),
                    value=label,
                    language_id=language_code,
                    valuetype_id="prefLabel",
                    list_item_id=uuid.uuid4(),
                )
                for language_code, label in labels_by_language.items()
            ],
        )

    def test_identifier_with_a_translated_type_exports_as_dcterms_identifier(self):
        identifier_type = self.make_type_reference(
            "https://vocab.getty.edu/aat/300404012",
            uuid.UUID(IDENTIFIER_TYPES_LIST_ID),
            {"ar": "معرّف", "en": "identifier"},
        )

        rdf_graph = self.write_statement(identifier_type, "zzreview")

        exported_graph = Graph().parse(
            data=rdf_graph.serialize(format="pretty-xml"), format="xml"
        )
        self.assertEqual(
            [
                str(identifier)
                for identifier in exported_graph.objects(None, DCTERMS.identifier)
            ],
            ["zzreview"],
        )


class ExportViewTests(TestCase):
    """Exports must be available to the Lingo Editor group without core Arches groups."""

    @classmethod
    def setUpTestData(cls):
        cls.lingo_editor = User.objects.create_user(
            username="lingo_editor_exporter", password="x"
        )
        cls.lingo_editor.groups.add(Group.objects.get(name=LINGO_EDITOR_GROUP_NAME))
        cls.lingo_exporter = User.objects.create_user(
            username="lingo_exporter", password="x"
        )
        cls.lingo_exporter.groups.add(Group.objects.get(name=LINGO_EXPORTER_GROUP_NAME))
        cls.non_editor = User.objects.create_user(
            username="non_editor_exporter", password="x"
        )
        cls.export_url = reverse("api-lingo-export")
        cls.export_payload = {"resourceid": str(uuid.uuid4()), "format": "xml"}

    @patch.object(
        LingoResourceExporter,
        "start",
        return_value={
            "success": True,
            "status": EXPORT_STATUS_COMPLETE,
            "file": {"name": "scheme.zip", "url": "/media/scheme.zip", "fileid": "1"},
            "data": {"load_id": "test-load-id"},
        },
    )
    def test_lingo_editor_can_start_export(self, mock_start):
        self.client.force_login(self.lingo_editor)

        response = self.client.post(self.export_url, self.export_payload)

        self.assertEqual(response.status_code, HTTPStatus.OK)
        self.assertTrue(mock_start.called)
        self.assertEqual(response.json()["result"], {"load_id": "test-load-id"})
        self.assertEqual(response.json()["status"], "complete")
        self.assertEqual(
            response.json()["file"],
            {"name": "scheme.zip", "url": "/media/scheme.zip", "fileid": "1"},
        )

    @patch.object(
        LingoResourceExporter,
        "start",
        return_value={
            "success": True,
            "status": EXPORT_STATUS_QUEUED,
            "data": DELEGATED_TO_CELERY,
        },
    )
    def test_export_delegated_to_celery_reports_queued_status(self, mock_start):
        self.client.force_login(self.lingo_editor)

        response = self.client.post(self.export_url, self.export_payload)

        self.assertEqual(response.status_code, HTTPStatus.OK)
        self.assertEqual(response.json()["status"], "queued")
        self.assertNotIn("file", response.json())

    @patch.object(
        LingoResourceExporter,
        "start",
        return_value={"success": False, "data": {"message": "export failed"}},
    )
    def test_failed_export_returns_error_response(self, mock_start):
        self.client.force_login(self.lingo_editor)

        response = self.client.post(self.export_url, self.export_payload)

        self.assertEqual(response.status_code, HTTPStatus.INTERNAL_SERVER_ERROR)
        self.assertFalse(response.json()["success"])

    @patch.object(
        LingoResourceExporter,
        "start",
        return_value={
            "success": False,
            "message": "needs a worker",
            "http_status": HTTPStatus.SERVICE_UNAVAILABLE,
        },
    )
    def test_refused_export_returns_the_exporters_status(self, mock_start):
        self.client.force_login(self.lingo_editor)

        response = self.client.post(self.export_url, self.export_payload)

        self.assertEqual(response.status_code, HTTPStatus.SERVICE_UNAVAILABLE)
        self.assertEqual(response.json()["message"], "needs a worker")
        self.assertNotIn("http_status", response.json())

    @patch.object(
        LingoResourceExporter,
        "start",
        return_value={
            "success": True,
            "status": EXPORT_STATUS_COMPLETE,
            "data": {"load_id": "test-load-id"},
        },
    )
    def test_lingo_exporter_can_start_export(self, mock_start):
        self.client.force_login(self.lingo_exporter)

        response = self.client.post(self.export_url, self.export_payload)

        self.assertEqual(response.status_code, HTTPStatus.OK)
        self.assertTrue(mock_start.called)

    def test_non_editor_cannot_start_export(self):
        self.client.force_login(self.non_editor)

        response = self.client.post(self.export_url, self.export_payload)

        self.assertEqual(response.status_code, HTTPStatus.FORBIDDEN)

    def test_anonymous_user_cannot_start_export(self):
        response = self.client.post(self.export_url, self.export_payload)

        self.assertEqual(response.status_code, HTTPStatus.FORBIDDEN)

    @override_settings(
        LINGO_ALLOW_ANONYMOUS_ACCESS=True, LINGO_ALLOW_ANONYMOUS_EXPORT=True
    )
    @patch.object(
        LingoResourceExporter,
        "start",
        return_value={
            "success": True,
            "status": EXPORT_STATUS_COMPLETE,
            "data": {"load_id": "test-load-id"},
        },
    )
    def test_anonymous_user_can_start_export_when_allowed(self, mock_start):
        response = self.client.post(self.export_url, self.export_payload)

        self.assertEqual(response.status_code, HTTPStatus.OK)
        self.assertTrue(mock_start.called)
