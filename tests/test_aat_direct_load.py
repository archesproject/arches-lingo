"""Tests for the direct tile-load path used by `load_aat`.

`--bypass-staging` replaces arches' `__arches_staging_to_tile` with COPY and
set-based SQL, so the rows that function would have written -- resources,
tiles, and the `resource_x_resource` entries derived from them -- are this
module's responsibility rather than core's.
"""

import threading
import uuid
from unittest.mock import patch

from django.contrib.auth.models import User
from django.db import connection, transaction
from django.http import HttpRequest
from django.test import TestCase, TransactionTestCase
from django.utils import timezone
from rdflib import Graph

from arches.app.models.models import (
    ETLModule,
    LoadEvent,
    ResourceIdentifier,
    ResourceInstance,
    ResourceXResource,
    TileModel,
)

from arches_lingo import const
from arches_lingo.etl_modules.migrate_to_lingo import LingoResourceImporter
from arches_lingo.models import ConceptIdentifierCounter
from arches_lingo.utils.aat.direct_tile_load import (
    TileValidationError,
    build_tiledata,
    load_resources_and_tiles,
    merge_into_tiledata,
    tiledata_for_copy,
)
from arches_lingo.utils.concept_lifecycle import (
    DRAFT_STATE_ID,
    EDITING_STATE_ID,
    LOCKED_STATE_ID,
    PUBLISHED_STATE_ID,
)
from arches_lingo.utils.skos import SKOSReader
from arches_lingo.utils.skos_reimport import TileReplacementPlan
from arches_lingo.utils.tile_triggers import (
    TILE_TRIGGER_LOCK_KEY,
    TileTriggersBusyError,
    tile_triggers_disabled,
)

from tests.tests import ViewTests


def silent(message):
    """Stand in for the `log` callable the loaders print through."""


class TiledataBuildTests(TestCase):
    def test_resource_references_get_a_cross_reference_id(self):
        """resource_x_resource is keyed on resourceXresourceId, so a reference
        written without one cannot be related back to its tile."""
        tiledata = build_tiledata(
            {
                "node-a": {
                    "value": [{"resourceId": "r1", "resourceXresourceId": ""}],
                    "datatype": "resource-instance-list",
                },
                "node-b": {"value": "plain", "datatype": "string"},
            }
        )
        self.assertNotEqual(tiledata["node-a"][0]["resourceXresourceId"], "")
        self.assertEqual(tiledata["node-b"], "plain")


class DirectWriteTestCase(TestCase):
    """Shared graph setup: the loaders write real tiles against real nodes."""

    @classmethod
    def setUpTestData(cls):
        ViewTests.load_controlled_lists()
        ViewTests.load_ontology()
        ViewTests.load_graphs()

    def make_resource_row(self, resource_id, graph_id, lifecycle_state_id):
        return (
            str(resource_id),
            graph_id,
            str(resource_id),
            str(lifecycle_state_id),
        )

    def make_tile_row(self, resource_id, nodegroup_id, tiledata, sortorder=0):
        return (
            str(uuid.uuid4()),
            str(resource_id),
            nodegroup_id,
            sortorder,
            tiledata_for_copy(tiledata),
        )

    def part_of_scheme_reference(self, scheme_id, cross_reference_id):
        return {
            const.CONCEPTS_PART_OF_SCHEME_NODEGROUP_ID: [
                {
                    "resourceId": str(scheme_id),
                    "relationship": const.TOP_CONCEPT_OF_ONTOLOGY_PROPERTY,
                    "inverseRelationship": "",
                    "resourceXresourceId": str(cross_reference_id),
                }
            ]
        }


class LoadResourcesAndTilesTests(DirectWriteTestCase):
    def test_resources_and_tiles_are_written_with_the_requested_state(self):
        scheme_id = uuid.uuid4()
        concept_id = uuid.uuid4()

        counts = load_resources_and_tiles(
            [
                self.make_resource_row(
                    scheme_id, const.SCHEMES_GRAPH_ID, LOCKED_STATE_ID
                ),
                self.make_resource_row(
                    concept_id, const.CONCEPTS_GRAPH_ID, LOCKED_STATE_ID
                ),
            ],
            [
                self.make_tile_row(
                    concept_id,
                    const.URI_NODEGROUP,
                    {const.URI_CONTENT_NODE: "http://vocab.getty.edu/aat/300000001"},
                )
            ],
            log=silent,
        )

        self.assertEqual(counts, {"resources": 2, "tiles": 1})
        concept = ResourceInstance.objects.get(pk=concept_id)
        self.assertEqual(concept.graph_id, uuid.UUID(const.CONCEPTS_GRAPH_ID))
        self.assertEqual(concept.resource_instance_lifecycle_state_id, LOCKED_STATE_ID)
        self.assertIsNotNone(concept.createdtime)
        tile = TileModel.objects.get(resourceinstance_id=concept_id)
        self.assertEqual(
            tile.data[const.URI_CONTENT_NODE],
            "http://vocab.getty.edu/aat/300000001",
        )

    def test_resource_references_become_relationships_keyed_on_the_tile(self):
        """`__arches_refresh_tile_resource_relationships` is not called on this
        path, so the rows it would have derived are built here instead."""
        scheme_id = uuid.uuid4()
        concept_id = uuid.uuid4()
        cross_reference_id = uuid.uuid4()

        load_resources_and_tiles(
            [
                self.make_resource_row(
                    scheme_id, const.SCHEMES_GRAPH_ID, LOCKED_STATE_ID
                ),
                self.make_resource_row(
                    concept_id, const.CONCEPTS_GRAPH_ID, LOCKED_STATE_ID
                ),
            ],
            [
                self.make_tile_row(
                    concept_id,
                    const.CONCEPTS_PART_OF_SCHEME_NODEGROUP_ID,
                    self.part_of_scheme_reference(scheme_id, cross_reference_id),
                )
            ],
            log=silent,
        )

        relationship = ResourceXResource.objects.get(resourcexid=cross_reference_id)
        self.assertEqual(relationship.from_resource_id, concept_id)
        self.assertEqual(relationship.to_resource_id, scheme_id)
        self.assertEqual(
            relationship.relationshiptype, const.TOP_CONCEPT_OF_ONTOLOGY_PROPERTY
        )
        # __arches_update_resource_x_resource_with_graphids is likewise skipped.
        self.assertEqual(
            relationship.from_resource_graph_id,
            uuid.UUID(const.CONCEPTS_GRAPH_ID),
        )
        self.assertEqual(
            relationship.to_resource_graph_id,
            uuid.UUID(const.SCHEMES_GRAPH_ID),
        )

    def test_a_reference_without_a_cross_reference_id_still_relates(self):
        """Values that reach the loader unprepared must not be dropped."""
        scheme_id = uuid.uuid4()
        concept_id = uuid.uuid4()

        load_resources_and_tiles(
            [
                self.make_resource_row(
                    scheme_id, const.SCHEMES_GRAPH_ID, LOCKED_STATE_ID
                ),
                self.make_resource_row(
                    concept_id, const.CONCEPTS_GRAPH_ID, LOCKED_STATE_ID
                ),
            ],
            [
                self.make_tile_row(
                    concept_id,
                    const.CONCEPTS_PART_OF_SCHEME_NODEGROUP_ID,
                    self.part_of_scheme_reference(scheme_id, ""),
                )
            ],
            log=silent,
        )

        self.assertEqual(
            ResourceXResource.objects.filter(from_resource_id=concept_id).count(),
            1,
        )

    def test_rerunning_over_existing_ids_neither_fails_nor_duplicates(self):
        """A resumed load resends resources it already wrote."""
        concept_id = uuid.uuid4()
        resource_rows = [
            self.make_resource_row(concept_id, const.CONCEPTS_GRAPH_ID, LOCKED_STATE_ID)
        ]

        load_resources_and_tiles(resource_rows, [], log=silent)
        load_resources_and_tiles(resource_rows, [], log=silent)

        self.assertEqual(ResourceInstance.objects.filter(pk=concept_id).count(), 1)

    def test_tiles_already_in_the_graph_keep_the_relationships_they_have(self):
        """The relationship pass reads from `tiles`, so without scoping it to
        the tiles just written it re-derives rows for concepts that were
        already loaded and collides on resource_x_resource's primary key."""
        existing_scheme = ResourceInstance.objects.create(
            graph_id=const.SCHEMES_GRAPH_ID, name="Scheme Made In The UI"
        )
        existing_concept = ResourceInstance.objects.create(
            graph_id=const.CONCEPTS_GRAPH_ID, name="Concept Made In The UI"
        )
        existing_cross_reference_id = uuid.uuid4()
        existing_tile = TileModel.objects.create(
            resourceinstance=existing_concept,
            nodegroup_id=const.CONCEPTS_PART_OF_SCHEME_NODEGROUP_ID,
            data=self.part_of_scheme_reference(
                existing_scheme.pk, existing_cross_reference_id
            ),
        )
        ResourceXResource.objects.create(
            resourcexid=existing_cross_reference_id,
            from_resource=existing_concept,
            to_resource=existing_scheme,
            tile=existing_tile,
            node_id=const.CONCEPTS_PART_OF_SCHEME_NODEGROUP_ID,
            created=timezone.now(),
            modified=timezone.now(),
        )

        loaded_scheme_id = uuid.uuid4()
        loaded_concept_id = uuid.uuid4()
        loaded_cross_reference_id = uuid.uuid4()

        load_resources_and_tiles(
            [
                self.make_resource_row(
                    loaded_scheme_id, const.SCHEMES_GRAPH_ID, LOCKED_STATE_ID
                ),
                self.make_resource_row(
                    loaded_concept_id, const.CONCEPTS_GRAPH_ID, LOCKED_STATE_ID
                ),
            ],
            [
                self.make_tile_row(
                    loaded_concept_id,
                    const.CONCEPTS_PART_OF_SCHEME_NODEGROUP_ID,
                    self.part_of_scheme_reference(
                        loaded_scheme_id, loaded_cross_reference_id
                    ),
                )
            ],
            log=silent,
        )

        self.assertEqual(
            ResourceXResource.objects.filter(
                from_resource_id=existing_concept.pk
            ).count(),
            1,
        )
        self.assertEqual(
            ResourceXResource.objects.get(
                from_resource_id=loaded_concept_id
            ).resourcexid,
            loaded_cross_reference_id,
        )

    def test_a_second_load_into_a_populated_graph_adds_only_its_own_rows(self):
        """A resumed or repeated load runs against a graph its earlier run
        already filled, which is where the relationship pass has to stop at the
        tiles in front of it."""
        scheme_id = uuid.uuid4()
        first_concept_id = uuid.uuid4()
        second_concept_id = uuid.uuid4()

        def load_concept(concept_id):
            load_resources_and_tiles(
                [
                    self.make_resource_row(
                        scheme_id, const.SCHEMES_GRAPH_ID, LOCKED_STATE_ID
                    ),
                    self.make_resource_row(
                        concept_id, const.CONCEPTS_GRAPH_ID, LOCKED_STATE_ID
                    ),
                ],
                [
                    self.make_tile_row(
                        concept_id,
                        const.CONCEPTS_PART_OF_SCHEME_NODEGROUP_ID,
                        self.part_of_scheme_reference(scheme_id, uuid.uuid4()),
                    )
                ],
                log=silent,
            )

        load_concept(first_concept_id)
        load_concept(second_concept_id)

        self.assertEqual(
            ResourceXResource.objects.filter(to_resource_id=scheme_id).count(), 2
        )


class TileTriggersDisabledTests(DirectWriteTestCase):
    """Each test runs inside TestCase's transaction, as the AAT pipeline's
    import runs inside its own, so these cover the savepoint path. The
    autocommit path is covered by TileTriggersLockTests."""

    def get_tile_trigger_states(self):
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT tgname, tgenabled FROM pg_trigger
                 WHERE tgrelid = 'tiles'::regclass
                   AND tgname IN (
                       '__arches_check_excess_tiles_trigger',
                       '__arches_trg_update_spatial_attributes'
                   )
                """
            )
            return set(dict(cursor.fetchall()).values())

    def load_concept_in_scheme(self, scheme_id):
        concept_id = uuid.uuid4()
        load_resources_and_tiles(
            [
                self.make_resource_row(
                    scheme_id, const.SCHEMES_GRAPH_ID, LOCKED_STATE_ID
                ),
                self.make_resource_row(
                    concept_id, const.CONCEPTS_GRAPH_ID, LOCKED_STATE_ID
                ),
            ],
            [
                self.make_tile_row(
                    concept_id,
                    const.CONCEPTS_PART_OF_SCHEME_NODEGROUP_ID,
                    self.part_of_scheme_reference(scheme_id, uuid.uuid4()),
                )
            ],
            log=silent,
        )

    def test_triggers_are_off_for_the_write_and_on_again_after_it(self):
        """The block starts with deferred trigger events from an earlier load
        still pending, as the concept load does after the scheme load."""
        scheme_id = uuid.uuid4()
        self.load_concept_in_scheme(scheme_id)

        with tile_triggers_disabled():
            self.assertEqual(self.get_tile_trigger_states(), {"D"})
            self.load_concept_in_scheme(scheme_id)

        self.assertEqual(self.get_tile_trigger_states(), {"O"})

        with self.assertRaises(RuntimeError):
            with tile_triggers_disabled():
                raise RuntimeError("write failed")

        self.assertEqual(self.get_tile_trigger_states(), {"O"})

    def test_a_nested_block_leaves_the_triggers_to_the_outer_one(self):
        with tile_triggers_disabled():
            with tile_triggers_disabled():
                pass
            self.assertEqual(self.get_tile_trigger_states(), {"D"})

        self.assertEqual(self.get_tile_trigger_states(), {"O"})


class TileTriggersLockTests(TransactionTestCase):
    # Without this, the flush after this test recreates content types with new
    # ids, and later serialized_rollback classes then fail restoring theirs.
    serialized_rollback = True

    def test_the_write_transaction_does_not_hold_a_lock_on_tiles(self):
        """Outside a transaction the triggers are toggled in autocommit, so the
        lock ALTER TABLE takes is released before the write begins, rather than
        blocking every other tile write until the load commits."""
        with tile_triggers_disabled(), transaction.atomic():
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT count(*) FROM pg_locks
                     WHERE relation = 'tiles'::regclass
                       AND pid = pg_backend_pid()
                       AND mode = 'ShareRowExclusiveLock'
                    """
                )
                self.assertEqual(cursor.fetchone()[0], 0)

    def test_a_second_load_is_refused_while_another_holds_the_triggers(self):
        lock_held = threading.Event()
        release_lock = threading.Event()

        def hold_lock_in_another_session():
            with connection.cursor() as cursor:
                cursor.execute("SELECT pg_advisory_lock(%s)", [TILE_TRIGGER_LOCK_KEY])
                lock_held.set()
                release_lock.wait()
                cursor.execute("SELECT pg_advisory_unlock(%s)", [TILE_TRIGGER_LOCK_KEY])
            connection.close()

        other_load = threading.Thread(target=hold_lock_in_another_session)
        other_load.start()
        lock_held.wait()
        try:
            with self.assertRaises(TileTriggersBusyError):
                with tile_triggers_disabled():
                    pass
        finally:
            release_lock.set()
            other_load.join()


class MergeIntoTiledataTests(DirectWriteTestCase):
    """Attribution adds two nodes to tiles that already exist, so the merge
    must leave the rest of `tiledata` alone."""

    def setUp(self):
        self.scheme = ResourceInstance.objects.create(
            graph_id=const.SCHEMES_GRAPH_ID, name="Merge Test Scheme"
        )
        self.concept = ResourceInstance.objects.create(
            graph_id=const.CONCEPTS_GRAPH_ID, name="Merge Test Concept"
        )
        self.label_tile = TileModel.objects.create(
            resourceinstance=self.concept,
            nodegroup_id=const.CONCEPT_NAME_NODEGROUP,
            data={
                const.CONCEPT_NAME_CONTENT_NODE: "trumpets",
                const.CONCEPT_NAME_LANGUAGE_NODE: "en",
            },
        )

    def source_reference(self, resource_id):
        return [
            {
                "resourceId": str(resource_id),
                "relationship": "",
                "inverseRelationship": "",
                "resourceXresourceId": "",
            }
        ]

    def test_added_nodes_do_not_displace_the_nodes_already_on_the_tile(self):
        merged = merge_into_tiledata(
            [
                (
                    self.label_tile.pk,
                    {
                        const.CONCEPT_NAME_DATA_ASSIGNMENT_OBJ_USED_NODE: self.source_reference(
                            self.scheme.pk
                        )
                    },
                )
            ],
            log=silent,
        )

        self.assertEqual(merged, 1)
        self.label_tile.refresh_from_db()
        self.assertEqual(
            self.label_tile.data[const.CONCEPT_NAME_CONTENT_NODE], "trumpets"
        )
        self.assertEqual(self.label_tile.data[const.CONCEPT_NAME_LANGUAGE_NODE], "en")
        self.assertEqual(
            self.label_tile.data[const.CONCEPT_NAME_DATA_ASSIGNMENT_OBJ_USED_NODE][0][
                "resourceId"
            ],
            str(self.scheme.pk),
        )

    def test_references_are_given_a_cross_reference_id_and_a_relationship(self):
        merge_into_tiledata(
            [
                (
                    self.label_tile.pk,
                    {
                        const.CONCEPT_NAME_DATA_ASSIGNMENT_OBJ_USED_NODE: self.source_reference(
                            self.scheme.pk
                        )
                    },
                )
            ],
            log=silent,
        )

        self.label_tile.refresh_from_db()
        cross_reference_id = self.label_tile.data[
            const.CONCEPT_NAME_DATA_ASSIGNMENT_OBJ_USED_NODE
        ][0]["resourceXresourceId"]
        self.assertNotEqual(cross_reference_id, "")
        relationship = ResourceXResource.objects.get(resourcexid=cross_reference_id)
        self.assertEqual(relationship.tile_id, self.label_tile.pk)
        self.assertEqual(relationship.to_resource_id, self.scheme.pk)

    def test_several_additions_for_one_tile_are_combined_into_a_single_row(self):
        """Two attribution entries can resolve to the same tile when they share
        a literal form and language; their references are pooled rather than
        the later entry's replacing the earlier's."""
        other_scheme = ResourceInstance.objects.create(
            graph_id=const.SCHEMES_GRAPH_ID, name="Second Source"
        )

        merged = merge_into_tiledata(
            [
                (
                    self.label_tile.pk,
                    {
                        const.CONCEPT_NAME_DATA_ASSIGNMENT_OBJ_USED_NODE: self.source_reference(
                            self.scheme.pk
                        ),
                        const.CONCEPT_NAME_DATA_ASSIGNMENT_ACTOR_NODE: self.source_reference(
                            other_scheme.pk
                        ),
                    },
                ),
                (
                    self.label_tile.pk,
                    {
                        const.CONCEPT_NAME_DATA_ASSIGNMENT_OBJ_USED_NODE: self.source_reference(
                            other_scheme.pk
                        )
                        + self.source_reference(self.scheme.pk)
                    },
                ),
            ],
            log=silent,
        )

        self.assertEqual(merged, 1)
        self.label_tile.refresh_from_db()
        self.assertEqual(
            [
                reference["resourceId"]
                for reference in self.label_tile.data[
                    const.CONCEPT_NAME_DATA_ASSIGNMENT_OBJ_USED_NODE
                ]
            ],
            [str(self.scheme.pk), str(other_scheme.pk)],
        )
        self.assertIn(
            const.CONCEPT_NAME_DATA_ASSIGNMENT_ACTOR_NODE, self.label_tile.data
        )

    def test_merging_twice_replaces_the_relationships_it_wrote(self):
        """The merge deletes and rebuilds relationships for the tiles it
        touches, so a rerun must not leave the first pass's rows behind."""
        addition = [
            (
                self.label_tile.pk,
                {
                    const.CONCEPT_NAME_DATA_ASSIGNMENT_OBJ_USED_NODE: self.source_reference(
                        self.scheme.pk
                    )
                },
            )
        ]

        merge_into_tiledata(addition, log=silent)
        merge_into_tiledata(addition, log=silent)

        self.assertEqual(
            ResourceXResource.objects.filter(tile_id=self.label_tile.pk).count(), 1
        )

    def test_no_additions_touches_nothing(self):
        self.assertEqual(merge_into_tiledata([], log=silent), 0)


class LoadDirectlyTests(DirectWriteTestCase):
    """`load_directly` turns the SKOS reader's mock tiles into the rows the
    loaders above write, and is where validation happens."""

    def setUp(self):
        self.importer = LingoResourceImporter(
            loadid=str(uuid.uuid4()), bypass_staging=True
        )
        self.importer.log = silent
        self.nodegroup_lookup, nodes = self.importer.get_graph_tree(
            const.CONCEPTS_GRAPH_ID
        )
        self.node_lookup = self.importer.get_node_lookup(nodes)

    def make_concept(self, resource_id, *label_values):
        return {
            "resourceinstanceid": resource_id,
            "type": "Concept",
            "legacyid": str(resource_id),
            "tile_data": [
                LingoResourceImporter.create_mock_tile_from_value(
                    {
                        "value": label_value,
                        "valuetype_id": "prefLabel",
                        "language_id": "en",
                    },
                    lang_lookup={},
                )
                for label_value in label_values
            ],
        }

    def test_mock_tiles_become_resources_and_tiles(self):
        resource_id = uuid.uuid4()

        with connection.cursor() as cursor:
            counts = self.importer.load_directly(
                cursor,
                [self.make_concept(resource_id, "trumpets")],
                self.nodegroup_lookup,
                self.node_lookup,
            )

        self.assertEqual(counts["resources"], 1)
        self.assertEqual(counts["tiles"], 1)
        tile = TileModel.objects.get(resourceinstance_id=resource_id)
        self.assertEqual(tile.data[const.CONCEPT_NAME_CONTENT_NODE], "trumpets")

    def test_tiles_sharing_a_nodegroup_get_increasing_sortorder(self):
        """The descriptor for a concept is read from its first tile by
        sortorder, so the order the reader produced has to survive the load."""
        resource_id = uuid.uuid4()

        with connection.cursor() as cursor:
            self.importer.load_directly(
                cursor,
                [self.make_concept(resource_id, "trumpets", "clarions")],
                self.nodegroup_lookup,
                self.node_lookup,
            )

        sortorders = list(
            TileModel.objects.filter(
                resourceinstance_id=resource_id,
                nodegroup_id=const.CONCEPT_NAME_NODEGROUP,
            )
            .order_by("sortorder")
            .values_list("sortorder", flat=True)
        )
        self.assertEqual(sortorders, [0, 1])

    def test_resources_take_the_graphs_initial_lifecycle_state(self):
        """`_post_import_identifier_setup` moves them to the requested state
        afterwards; until then they hold what the graph starts them in."""
        resource_id = uuid.uuid4()

        with connection.cursor() as cursor:
            self.importer.load_directly(
                cursor,
                [self.make_concept(resource_id, "trumpets")],
                self.nodegroup_lookup,
                self.node_lookup,
            )

        concept = ResourceInstance.objects.get(pk=resource_id)
        self.assertEqual(concept.resource_instance_lifecycle_state_id, DRAFT_STATE_ID)

    def test_an_invalid_tile_stops_the_load_before_anything_is_written(self):
        """Staging records a bad value as a load error after the fact, against
        rows already written. Off that path the load has to fail first instead,
        so `create_tile_value` reporting a tile invalid must abort everything --
        including the resources of concepts that validated."""
        good_concept = self.make_concept(uuid.uuid4(), "trumpets")
        bad_concept = self.make_concept(uuid.uuid4(), "clarions")

        def reject_the_second_concept(cursor, mock_tile, *args, **kwargs):
            passes = mock_tile["appellative_status"] is not bad_tile
            return {}, passes

        bad_tile = bad_concept["tile_data"][0]["appellative_status"]
        with patch.object(
            self.importer, "create_tile_value", side_effect=reject_the_second_concept
        ):
            with connection.cursor() as cursor:
                with self.assertRaises(TileValidationError) as raised:
                    self.importer.load_directly(
                        cursor,
                        [good_concept, bad_concept],
                        self.nodegroup_lookup,
                        self.node_lookup,
                    )

        self.assertIn("1 value(s) failed validation", str(raised.exception))
        self.assertFalse(
            ResourceInstance.objects.filter(
                pk=good_concept["resourceinstanceid"]
            ).exists()
        )

    def read_concept_labels_from_skos(self, resource_id, *label_values):
        """Read the labels from a parsed file, as `load_aat` does, rather than
        building them from plain strings: rdflib gives a label as a Literal."""
        concept_uri = "https://example.org/thesaurus/trumpets"
        graph = Graph().parse(
            format="turtle",
            data=f"""
                @prefix skos: <http://www.w3.org/2004/02/skos/core#> .
                <https://example.org/thesaurus> a skos:ConceptScheme .
                <{concept_uri}> skos:inScheme <https://example.org/thesaurus> ;
                    skos:prefLabel {", ".join(f'"{label}"@en' for label in label_values)} .
            """,
        )
        _, (concept,) = SKOSReader().extract_concepts_from_skos_for_lingo_import(
            graph, pinned_resource_ids={concept_uri: resource_id}
        )
        concept["tile_data"] = [
            mock_tile
            for mock_tile in concept["tile_data"]
            if "appellative_status" in mock_tile
        ]
        return concept

    def test_overwrite_keeps_unchanged_tiles_with_their_provenance(self):
        resource_id = uuid.uuid4()
        with connection.cursor() as cursor:
            self.importer.load_directly(
                cursor,
                [
                    self.read_concept_labels_from_skos(
                        resource_id, "trumpets", "clarions"
                    )
                ],
                self.nodegroup_lookup,
                self.node_lookup,
            )
        trumpets_label = TileModel.objects.get(
            resourceinstance_id=resource_id,
            **{f"data__{const.CONCEPT_NAME_CONTENT_NODE}": "trumpets"},
        )
        label_source = [{"resourceId": str(uuid.uuid4()), "resourceXresourceId": ""}]
        trumpets_label.data[const.CONCEPT_NAME_DATA_ASSIGNMENT_OBJ_USED_NODE] = (
            label_source
        )
        trumpets_label.save()

        self.importer.tile_replacement_plan = TileReplacementPlan(
            replaced_resource_ids={resource_id}
        )
        with connection.cursor() as cursor:
            self.importer.load_directly(
                cursor,
                [self.read_concept_labels_from_skos(resource_id, "trumpets", "horns")],
                self.nodegroup_lookup,
                self.node_lookup,
            )

        labels_by_content = {
            label.data[const.CONCEPT_NAME_CONTENT_NODE]: label
            for label in TileModel.objects.filter(resourceinstance_id=resource_id)
        }
        self.assertEqual(set(labels_by_content), {"trumpets", "horns"})
        self.assertEqual(labels_by_content["trumpets"].pk, trumpets_label.pk)
        self.assertEqual(
            labels_by_content["trumpets"].data[
                const.CONCEPT_NAME_DATA_ASSIGNMENT_OBJ_USED_NODE
            ],
            label_source,
        )

    def test_nothing_to_load_is_not_an_error(self):
        with connection.cursor() as cursor:
            counts = self.importer.load_directly(
                cursor, [], self.nodegroup_lookup, self.node_lookup
            )

        self.assertEqual(counts, {"resources": 0, "tiles": 0})

    def run_bypassed_load(self, resource_id, skip_indexing):
        load_event = LoadEvent.objects.create(
            user_id=1,
            etl_module=ETLModule.objects.get(slug="migrate-to-lingo"),
            status="running",
        )
        importer = LingoResourceImporter(
            loadid=str(load_event.loadid),
            userid=1,
            bypass_staging=True,
            skip_indexing=skip_indexing,
        )
        importer.log = silent
        importer.thesaurus_name = "trumpets"
        importer.schemes = []
        importer.concepts = [self.make_concept(resource_id, "trumpets")]
        importer.run_load_task()
        load_event.refresh_from_db()
        return load_event

    @patch("arches_lingo.etl_modules.migrate_to_lingo.index_resources")
    @patch("arches_lingo.etl_modules.migrate_to_lingo.notify_completion")
    def test_a_bypassed_load_is_recorded_as_complete(
        self, mock_notify_completion, mock_index_resources
    ):
        """The completion notice reads the load event, so a load that skips
        staging has to mark it finished itself or is reported as failed."""
        load_event = self.run_bypassed_load(uuid.uuid4(), skip_indexing=True)

        self.assertEqual(load_event.status, "indexed")
        self.assertTrue(load_event.complete)
        self.assertTrue(load_event.successful)
        self.assertEqual(
            mock_notify_completion.call_args.args[0], "trumpets import completed"
        )
        mock_index_resources.assert_not_called()

    @patch("arches_lingo.etl_modules.migrate_to_lingo.notify_completion")
    def test_a_load_saved_without_indexing_is_reported_as_completed(
        self, mock_notify_completion
    ):
        """Arches marks a load saved with index=False as "completed" rather
        than "indexed", which is still a successful import."""
        load_event = LoadEvent.objects.create(
            user_id=1,
            etl_module=ETLModule.objects.get(slug="migrate-to-lingo"),
            status="completed",
        )
        importer = LingoResourceImporter(loadid=str(load_event.loadid), userid=1)
        importer.thesaurus_name = "trumpets"

        importer._finalize_import()

        self.assertEqual(
            mock_notify_completion.call_args.args[0], "trumpets import completed"
        )

    @patch("arches_lingo.etl_modules.migrate_to_lingo.index_resources")
    @patch("arches_lingo.etl_modules.migrate_to_lingo.notify_completion")
    def test_a_bypassed_load_indexes_what_it_wrote_unless_told_not_to(
        self, mock_notify_completion, mock_index_resources
    ):
        resource_id = uuid.uuid4()

        self.run_bypassed_load(resource_id, skip_indexing=False)

        self.assertEqual(mock_index_resources.call_args.args[0], [resource_id])
        self.assertTrue(
            mock_index_resources.call_args.kwargs["recalculate_descriptors"]
        )


class PostImportIdentifierSetupTests(DirectWriteTestCase):
    """`--import-identifiers` publishes what a load creates and nothing else."""

    def setUp(self):
        self.scheme_id = uuid.uuid4()
        self.existing_concept_id = uuid.uuid4()
        self.new_concept_id = uuid.uuid4()
        load_resources_and_tiles(
            [
                self.make_resource_row(
                    self.scheme_id, const.SCHEMES_GRAPH_ID, EDITING_STATE_ID
                ),
                self.make_resource_row(
                    self.existing_concept_id, const.CONCEPTS_GRAPH_ID, EDITING_STATE_ID
                ),
                self.make_resource_row(
                    self.new_concept_id, const.CONCEPTS_GRAPH_ID, DRAFT_STATE_ID
                ),
            ],
            self.concept_tile_rows(self.existing_concept_id, "300000001")
            + self.concept_tile_rows(self.new_concept_id, "300000002"),
            log=silent,
        )
        self.importer = LingoResourceImporter(
            loadid=str(uuid.uuid4()),
            userid=1,
            import_identifiers=True,
            namespace_template="https://example.org/thesaurus/{identifier}",
        )
        self.importer.log = silent
        self.importer.schemes = [{"resourceinstanceid": self.scheme_id}]
        self.importer.concepts = [
            {"resourceinstanceid": self.existing_concept_id},
            {"resourceinstanceid": self.new_concept_id},
        ]

    def concept_tile_rows(self, concept_id, identifier):
        return [
            self.make_tile_row(
                concept_id,
                const.CONCEPTS_PART_OF_SCHEME_NODEGROUP_ID,
                self.part_of_scheme_reference(self.scheme_id, uuid.uuid4()),
            ),
            self.make_tile_row(
                concept_id,
                const.IDENTIFIER_NODEGROUP,
                {const.IDENTIFIER_CONTENT_NODE: identifier},
            ),
        ]

    def lifecycle_state_of(self, resource_id):
        return ResourceInstance.objects.get(
            pk=resource_id
        ).resource_instance_lifecycle_state_id

    def test_replaced_resources_past_draft_keep_their_state_and_get_identifiers(
        self,
    ):
        # A Draft scheme locked and unlocked again is in Editing but was never
        # published, so its concepts have no recorded identifiers yet.
        self.importer.tile_replacement_plan = TileReplacementPlan(
            replaced_resource_ids={
                self.scheme_id,
                self.existing_concept_id,
            }
        )

        self.importer._post_import_identifier_setup()
        self.importer._post_import_identifier_setup()

        self.assertEqual(self.lifecycle_state_of(self.scheme_id), EDITING_STATE_ID)
        self.assertEqual(
            self.lifecycle_state_of(self.existing_concept_id), EDITING_STATE_ID
        )
        self.assertEqual(
            self.lifecycle_state_of(self.new_concept_id), PUBLISHED_STATE_ID
        )
        self.assertCountEqual(
            ResourceIdentifier.objects.filter(
                resourceid__in=[self.existing_concept_id, self.new_concept_id]
            ).values_list("resourceid", "identifier"),
            [
                (self.existing_concept_id, "300000001"),
                (self.new_concept_id, "300000002"),
            ],
        )
        self.assertEqual(
            ConceptIdentifierCounter.objects.get(scheme_id=self.scheme_id).next_number,
            300000003,
        )
        self.assertEqual(
            TileModel.objects.filter(
                resourceinstance_id=self.scheme_id,
                nodegroup_id=const.NAMESPACE_NODEGROUP,
            ).count(),
            1,
        )

    def test_replaced_resources_still_draft_are_set_up_like_new_ones(self):
        ResourceInstance.objects.filter(pk=self.scheme_id).update(
            resource_instance_lifecycle_state_id=DRAFT_STATE_ID
        )
        ResourceIdentifier.objects.create(
            resourceid_id=self.existing_concept_id,
            identifier="41",
            source="arches-lingo",
            identifier_type="identifier",
        )
        self.importer.tile_replacement_plan = TileReplacementPlan(
            replaced_resource_ids={
                self.scheme_id,
                self.existing_concept_id,
                self.new_concept_id,
            }
        )

        self.importer._post_import_identifier_setup()

        self.assertEqual(self.lifecycle_state_of(self.scheme_id), PUBLISHED_STATE_ID)
        self.assertEqual(
            self.lifecycle_state_of(self.existing_concept_id), EDITING_STATE_ID
        )
        self.assertEqual(
            self.lifecycle_state_of(self.new_concept_id), PUBLISHED_STATE_ID
        )
        self.assertCountEqual(
            ResourceIdentifier.objects.filter(
                resourceid__in=[self.existing_concept_id, self.new_concept_id]
            ).values_list("resourceid", "identifier"),
            [(self.existing_concept_id, "41"), (self.new_concept_id, "300000002")],
        )
        self.assertEqual(
            ConceptIdentifierCounter.objects.get(scheme_id=self.scheme_id).next_number,
            300000003,
        )

    def test_ignore_sets_up_new_concepts_and_leaves_the_existing_scheme_alone(self):
        self.importer.imported_scheme_id = self.scheme_id
        self.importer.schemes = []
        self.importer.concepts = [{"resourceinstanceid": self.new_concept_id}]

        self.importer._post_import_identifier_setup()

        self.assertEqual(self.lifecycle_state_of(self.scheme_id), EDITING_STATE_ID)
        self.assertEqual(
            self.lifecycle_state_of(self.new_concept_id), PUBLISHED_STATE_ID
        )
        self.assertEqual(
            list(
                ResourceIdentifier.objects.filter(
                    resourceid=self.new_concept_id
                ).values_list("identifier", flat=True)
            ),
            ["300000002"],
        )
        self.assertFalse(
            TileModel.objects.filter(
                resourceinstance_id=self.scheme_id,
                nodegroup_id=const.NAMESPACE_NODEGROUP,
            ).exists()
        )

    def test_nothing_is_set_up_when_ignore_dropped_everything(self):
        self.importer.imported_scheme_id = self.scheme_id
        self.importer.schemes = []
        self.importer.concepts = []

        self.importer._post_import_identifier_setup()

        self.assertEqual(self.lifecycle_state_of(self.new_concept_id), DRAFT_STATE_ID)
        self.assertFalse(
            ResourceIdentifier.objects.filter(resourceid=self.new_concept_id).exists()
        )

    def test_an_http_request_cannot_turn_identifier_setup_on(self):
        request = HttpRequest()
        request.method = "POST"
        request.user = User.objects.get(username="admin")
        request.POST["module"] = str(ETLModule.objects.get(slug="migrate-to-lingo").pk)
        request.POST["load_id"] = str(uuid.uuid4())
        request.POST["import_identifiers"] = "true"

        importer = LingoResourceImporter(request=request)

        self.assertFalse(importer.import_identifiers)
