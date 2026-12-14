import json
import uuid
import datetime
from http import HTTPStatus
from pathlib import Path

from django.conf import settings
from django.contrib.auth.models import AnonymousUser, Group, User
from django.core import management
from django.test import TestCase, override_settings
from django.test.utils import captured_stdout
from django.urls import reverse

from arches.app.datatypes.datatypes import DataTypeFactory
from arches.app.models.models import ResourceInstance, ResourceXResource, TileModel
from arches.app.utils.betterJSONSerializer import JSONDeserializer
from arches.app.utils.data_management.resource_graphs.importer import (
    import_graph as ResourceGraphImporter,
)

from arches.extensions.controlled_lists.management.commands.packages import (
    Command as ControlledListsPackageCommand,
)

from arches_lingo.permissions import (
    is_lingo_editor,
    is_lingo_exporter,
)
from arches_lingo.const import (
    LINGO_EDITOR_GROUP_NAME,
    LINGO_EXPORTER_GROUP_NAME,
    CONCEPTS_GRAPH_ID,
    SCHEMES_GRAPH_ID,
    TOP_CONCEPT_OF_NODE_AND_NODEGROUP,
    CLASSIFICATION_STATUS_NODEGROUP,
    CLASSIFICATION_STATUS_ASCRIBED_CLASSIFICATION_NODEID,
    CONCEPT_TYPE_NODEGROUP,
    CONCEPT_TYPE_NODEID,
    CONCEPTS_PART_OF_SCHEME_NODEGROUP_ID,
    CONCEPT_NAME_NODEGROUP,
    CONCEPT_NAME_CONTENT_NODE,
    CONCEPT_NAME_LANGUAGE_NODE,
    CONCEPT_NAME_TYPE_NODE,
    GUIDE_TERM_URI,
    SCHEME_NAME_NODEGROUP,
    SCHEME_NAME_CONTENT_NODE,
    SCHEME_NAME_LANGUAGE_NODE,
    SCHEME_NAME_TYPE_NODE,
    LABEL_LIST_ID,
)
from arches_lingo.utils.concept_builder import ConceptBuilder

# these tests can be run from the command line via
# python manage.py test tests.tests --settings="tests.test_settings"


class SchemeWithConceptsTestCase(TestCase):
    """A scheme with five concepts, each narrower than the last, and an admin
    logged in. Subclass this rather than ViewTests to reuse the data without
    re-running ViewTests' own tests."""

    graph_fixtures = ["Scheme.json", "Concept.json"]

    @classmethod
    def load_ontology(cls):
        path = Path(settings.APP_ROOT) / "pkg" / "ontologies" / "takin"
        management.call_command("load_ontology", source=path, verbosity=0)

    @classmethod
    def load_graphs(cls):
        path = Path(settings.APP_ROOT) / "pkg" / "graphs" / "resource_models"
        for file_path in cls.graph_fixtures:
            with captured_stdout(), open(path / file_path, "r") as graph_file:
                archesfile = JSONDeserializer().deserialize(graph_file)
                ResourceGraphImporter(archesfile["graph"], overwrite_graphs=True)

    @classmethod
    def load_controlled_lists(cls):
        cmd = ControlledListsPackageCommand()
        package_dir = Path(settings.APP_ROOT) / "pkg"
        cmd.load_concepts(package_dir, "overwrite", "keep", True)

    @classmethod
    def setUpTestData(cls):
        cls.load_controlled_lists()
        cls.load_ontology()
        cls.load_graphs()
        cls.admin = User.objects.get(username="admin")

        # Create a scheme with five concepts, each one narrower than the last,
        # and each concept after the top concept also narrower than the top.
        cls.scheme = ResourceInstance.objects.create(
            graph_id=SCHEMES_GRAPH_ID, name="Test Scheme"
        )

        reference = DataTypeFactory().get_instance("reference")
        label_config = {"controlledList": LABEL_LIST_ID}
        prefLabel_reference_dt = reference.transform_value_for_tile(
            "prefLabel", **label_config
        )

        TileModel.objects.create(
            resourceinstance=cls.scheme,
            nodegroup_id=SCHEME_NAME_NODEGROUP,
            data={
                SCHEME_NAME_CONTENT_NODE: "Test Scheme",
                SCHEME_NAME_TYPE_NODE: prefLabel_reference_dt,
                SCHEME_NAME_LANGUAGE_NODE: "en",
            },
        )

        MAX_DEPTH = 5
        CONCEPT_COUNT = 5
        cls.concepts = [
            ResourceInstance(graph_id=CONCEPTS_GRAPH_ID, name=f"Concept {num + 1}")
            for num in range(CONCEPT_COUNT)
        ]
        for concept in cls.concepts:
            concept.save()

        concept_tiles = []
        resource_x_resource_records = []
        for index, concept in enumerate(cls.concepts):
            # Create label tile
            concept_tiles.append(
                TileModel(
                    resourceinstance=concept,
                    nodegroup_id=CONCEPT_NAME_NODEGROUP,
                    data={
                        CONCEPT_NAME_CONTENT_NODE: f"Concept {index + 1}",
                        CONCEPT_NAME_TYPE_NODE: prefLabel_reference_dt,
                        CONCEPT_NAME_LANGUAGE_NODE: "en",
                    },
                )
            )
            # Create part of scheme tile
            part_of_scheme_rxr = ResourceXResource(
                from_resource=concept,
                from_resource_graph_id=CONCEPTS_GRAPH_ID,
                to_resource=cls.scheme,
                to_resource_graph_id=SCHEMES_GRAPH_ID,
                created=datetime.datetime.now(),
                modified=datetime.datetime.now(),
            )
            resource_x_resource_records.append(part_of_scheme_rxr)
            concept_tiles.append(
                TileModel(
                    resourceinstance=concept,
                    nodegroup_id=CONCEPTS_PART_OF_SCHEME_NODEGROUP_ID,
                    data={
                        CONCEPTS_PART_OF_SCHEME_NODEGROUP_ID: [
                            {
                                "resourceId": str(cls.scheme.pk),
                                "resourceXresourceId": str(part_of_scheme_rxr.pk),
                            },
                        ],
                    },
                )
            )
            # Create top concept/narrower tile
            if index == 0:
                top_concept_rxr = ResourceXResource(
                    from_resource=concept,
                    from_resource_graph_id=CONCEPTS_GRAPH_ID,
                    to_resource=cls.scheme,
                    to_resource_graph_id=SCHEMES_GRAPH_ID,
                    created=datetime.datetime.now(),
                    modified=datetime.datetime.now(),
                )
                resource_x_resource_records.append(top_concept_rxr)
                concept_tiles.append(
                    TileModel(
                        resourceinstance=concept,
                        nodegroup_id=TOP_CONCEPT_OF_NODE_AND_NODEGROUP,
                        data={
                            TOP_CONCEPT_OF_NODE_AND_NODEGROUP: [
                                {
                                    "resourceId": str(cls.scheme.pk),
                                    "resourceXresourceId": str(top_concept_rxr.pk),
                                },
                            ],
                        },
                    )
                )
            elif index < MAX_DEPTH:
                narrower_hierarchy_rxr = ResourceXResource(
                    from_resource=concept,
                    from_resource_graph_id=CONCEPTS_GRAPH_ID,
                    to_resource=cls.concepts[index - 1],
                    to_resource_graph_id=CONCEPTS_GRAPH_ID,
                    created=datetime.datetime.now(),
                    modified=datetime.datetime.now(),
                )
                broader_hierarchy_rxr = ResourceXResource(
                    from_resource=concept,
                    from_resource_graph_id=CONCEPTS_GRAPH_ID,
                    to_resource=cls.concepts[0],
                    to_resource_graph_id=CONCEPTS_GRAPH_ID,
                    created=datetime.datetime.now(),
                    modified=datetime.datetime.now(),
                )
                resource_x_resource_records.append(narrower_hierarchy_rxr)
                resource_x_resource_records.append(broader_hierarchy_rxr)
                concept_tiles.append(
                    TileModel(
                        resourceinstance=concept,
                        nodegroup_id=CLASSIFICATION_STATUS_NODEGROUP,
                        data={
                            CLASSIFICATION_STATUS_ASCRIBED_CLASSIFICATION_NODEID: [
                                # Previous concept
                                {
                                    "resourceId": str(cls.concepts[index - 1].pk),
                                    "resourceXresourceId": str(
                                        narrower_hierarchy_rxr.pk
                                    ),
                                },
                                # Also add top concept
                                {
                                    "resourceId": str(cls.concepts[0].pk),
                                    "resourceXresourceId": str(
                                        broader_hierarchy_rxr.pk
                                    ),
                                },
                            ],
                        },
                    )
                )
            else:
                broader_hierarchy_rxr = ResourceXResource(
                    from_resource=concept,
                    from_resource_graph_id=CONCEPTS_GRAPH_ID,
                    to_resource=cls.concepts[0],
                    to_resource_graph_id=CONCEPTS_GRAPH_ID,
                    created=datetime.datetime.now(),
                    modified=datetime.datetime.now(),
                )
                resource_x_resource_records.append(broader_hierarchy_rxr)
                concept_tiles.append(
                    TileModel(
                        resourceinstance=concept,
                        nodegroup_id=CLASSIFICATION_STATUS_NODEGROUP,
                        data={
                            CLASSIFICATION_STATUS_ASCRIBED_CLASSIFICATION_NODEID: [
                                # Top concept only
                                {
                                    "resourceId": str(cls.concepts[0].pk),
                                    "resourceXresourceId": str(
                                        broader_hierarchy_rxr.pk
                                    ),
                                },
                            ],
                        },
                    )
                )
        TileModel.objects.bulk_create(concept_tiles)
        ResourceXResource.objects.bulk_create(resource_x_resource_records)

    def setUp(self):
        self.client.force_login(self.admin)


class ViewTests(SchemeWithConceptsTestCase):
    def test_get_concept_trees(self):
        with self.assertNumQueries(9):
            # 1: session
            # 2: auth
            # 3: select broader tiles (narrower_exists_map), subquery for labels
            # 4: select top concept tiles, subquery for labels
            # 5: select guide term concept type tiles
            # 6: select schemes, subquery for labels
            # 7: languages
            # 8: resource_instance_lifecycle_state_id per resource instance
            # 9: resource_instance_lifecycle_state names lookup
            response = self.client.get(reverse("api-concepts"))

        self.assertEqual(response.status_code, 200)
        result = json.loads(response.content)
        scheme = result["schemes"][0]

        self.assertEqual(scheme["labels"][0]["value"], "Test Scheme")
        self.assertEqual(scheme["labels"][0]["valuetype_id"], "prefLabel")
        self.assertIn("resource_instance_lifecycle_state_id", scheme)
        self.assertIsNotNone(scheme["resource_instance_lifecycle_state_id"])
        self.assertIn("resource_instance_lifecycle_state_name", scheme)
        self.assertIsNotNone(scheme["resource_instance_lifecycle_state_name"])
        self.assertEqual(len(scheme["top_concepts"]), 1)
        top = scheme["top_concepts"][0]
        self.assertEqual(top["labels"][0]["value"], "Concept 1")
        self.assertIn("resource_instance_lifecycle_state_id", top)
        self.assertIsNotNone(top["resource_instance_lifecycle_state_id"])
        self.assertIn("resource_instance_lifecycle_state_name", top)
        self.assertIsNotNone(top["resource_instance_lifecycle_state_name"])
        # Shallow response: no narrower array, but has_narrower flag.
        self.assertNotIn("narrower", top)
        self.assertTrue(top["has_narrower"])

    def test_concept_relationships_returns_404_for_missing_concept(self):
        with self.assertLogs("django.request", level="WARNING"):
            response = self.client.get(
                reverse("api-lingo-concept-relationships"),
                {"concept": str(uuid.uuid4())},
            )
        self.assertEqual(response.status_code, HTTPStatus.NOT_FOUND)

    def test_get_concept_children(self):
        response = self.client.get(
            reverse(
                "api-concept-children",
                kwargs={"concept_id": self.concepts[0].pk},
            )
        )
        self.assertEqual(response.status_code, 200)
        result = json.loads(response.content)

        self.assertIn("children", result)
        self.assertEqual(len(result["children"]), 4)
        self.assertEqual(
            {c["labels"][0]["value"] for c in result["children"]},
            {"Concept 2", "Concept 3", "Concept 4", "Concept 5"},
        )
        # Each child should have a has_narrower flag but no narrower array.
        for child in result["children"]:
            self.assertIn("has_narrower", child)
            self.assertNotIn("narrower", child)

        # Concept 2 should report has_narrower=True (it has Concept 3 as child).
        concept_2 = next(
            concept
            for concept in result["children"]
            if concept["labels"][0]["value"] == "Concept 2"
        )
        self.assertTrue(concept_2["has_narrower"])

    def test_get_leaf_concept_children(self):
        # Concepts 3-5 have no narrower children.
        response = self.client.get(
            reverse(
                "api-concept-children",
                kwargs={"concept_id": self.concepts[2].pk},
            )
        )
        self.assertEqual(response.status_code, 200)
        result = json.loads(response.content)
        # Concept 3 has Concept 4 as narrower.
        self.assertEqual(len(result["children"]), 1)

    def test_lifecycle_states_endpoint(self):
        response = self.client.get(reverse("api-lingo-lifecycle-states"))

        self.assertEqual(response.status_code, 200)
        result = json.loads(response.content)
        self.assertIsInstance(result, list)
        self.assertGreater(len(result), 0)
        for lifecycle_state in result:
            self.assertIn("id", lifecycle_state)
            self.assertIn("name", lifecycle_state)
            self.assertIsInstance(lifecycle_state["id"], str)
            self.assertIsInstance(lifecycle_state["name"], str)

    def test_search(self):
        cases = (
            # Fuzzy match: finds all 5 concepts
            ["term=Concept 1", 5],
            ["term=Concept 1&maxEditDistance=0", 1],
            ["term=Concept 1&exact=true", 1],
            ["term=Concept 0&exact=true", 0],
            ["term=Concept 1&items=4", 4],
            ["term=Concept 1&items=4&page=2", 1],
            # Containment
            ["term=Con", 5],
            ["term=Con&maxEditDistance=0", 5],
            ["term=Con&exact=True", 0],
        )
        for query, expected_result_count in cases:
            with self.subTest(query=query):
                response = self.client.get(reverse("api-search"), QUERY_STRING=query)
                result = json.loads(response.content)
                self.assertEqual(len(result["data"]), expected_result_count, result)

    def test_lineage(self):
        # Supplement the test data with a tile that makes Concept 5
        # also a top concept of the scheme (in addition to Concept 1).
        TileModel.objects.create(
            resourceinstance=self.concepts[4],
            nodegroup_id=TOP_CONCEPT_OF_NODE_AND_NODEGROUP,
            data={
                TOP_CONCEPT_OF_NODE_AND_NODEGROUP: [
                    {"resourceId": str(self.scheme.pk)},
                ],
            },
        )

        response = self.client.get(
            reverse("api-search"), QUERY_STRING="term=Concept 5&maxEditDistance=0"
        )
        result = json.loads(response.content)

        self.assertIs(result["data"][0]["polyhierarchical"], True)
        # Since each concept was also created with a broader concept tile for
        # the top concept (Concept 1), Concept 5 has 4 paths back to root, plus
        # another path directly to the Scheme from the extra tile created above.
        self.assertEqual(
            sorted(
                [concept["labels"][0]["value"] for concept in path]
                for path in result["data"][0]["parents"]
            ),
            [
                [
                    "Test Scheme",
                    "Concept 1",
                    "Concept 2",
                    "Concept 3",
                    "Concept 4",
                    "Concept 5",
                ],
                ["Test Scheme", "Concept 1", "Concept 3", "Concept 4", "Concept 5"],
                ["Test Scheme", "Concept 1", "Concept 4", "Concept 5"],
                ["Test Scheme", "Concept 1", "Concept 5"],
                ["Test Scheme", "Concept 5"],
            ],
        )

    def test_like_wildcards_in_search_term_match_literally(self):
        for wildcard_term in ["Concept _", "Concept %", "%"]:
            with self.subTest(wildcard_term=wildcard_term):
                response = self.client.get(
                    reverse("api-search"),
                    {"term": wildcard_term, "maxEditDistance": 0},
                )
                self.assertEqual(json.loads(response.content)["data"], [])

    def test_invalid_search_term(self):
        with self.assertLogs("django.request", level="WARNING"):
            response = self.client.get(
                reverse("api-search"), QUERY_STRING="term=" + ("!" * 256)
            )
        self.assertContains(
            response,
            "Fuzzy search terms cannot exceed 255 characters.",
            status_code=HTTPStatus.BAD_REQUEST,
        )

    def test_invalid_edit_distance(self):
        with self.assertLogs("django.request", level="WARNING"):
            response = self.client.get(
                reverse("api-search"), QUERY_STRING="term=test&maxEditDistance=?"
            )
        self.assertContains(
            response,
            "Edit distance could not be converted to an integer.",
            status_code=HTTPStatus.BAD_REQUEST,
        )

    def test_get_scheme_without_top_concepts(self):
        response = self.client.get(
            reverse("api-lingo-scheme", kwargs={"pk": self.scheme.pk})
        )
        self.assertEqual(response.status_code, 200)
        result = json.loads(response.content)
        self.assertEqual(result["labels"][0]["value"], "Test Scheme")
        self.assertNotIn("top_concepts", result)

    def test_get_scheme_with_top_concepts(self):
        response = self.client.get(
            reverse("api-lingo-scheme", kwargs={"pk": self.scheme.pk}),
            {"include_top_concepts": "true"},
        )
        self.assertEqual(response.status_code, 200)
        result = json.loads(response.content)
        self.assertEqual(result["labels"][0]["value"], "Test Scheme")
        self.assertIn("top_concepts", result)
        self.assertEqual(len(result["top_concepts"]), 1)
        top = result["top_concepts"][0]
        self.assertEqual(top["labels"][0]["value"], "Concept 1")
        self.assertEqual(top["narrower"], [])

    def test_get_scheme_not_found(self):
        nonexistent_id = uuid.uuid4()
        with self.assertLogs("django.request", level="WARNING"):
            response = self.client.get(
                reverse("api-lingo-scheme", kwargs={"pk": nonexistent_id})
            )
        self.assertEqual(response.status_code, 404)

    def test_scheme_label_counts(self):
        """The existing test data has 5 concepts each with one English label."""
        response = self.client.get(
            reverse("api-lingo-scheme-label-counts", kwargs={"pk": self.scheme.pk})
        )
        self.assertEqual(response.status_code, 200)
        result = json.loads(response.content)

        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["code"], "en")
        self.assertEqual(result[0]["count"], 5)
        self.assertEqual(result[0]["language"], "English")

    def test_scheme_label_counts_multiple_languages(self):
        """Add German labels to some concepts and verify counts."""
        # Add German labels to the first two concepts
        for concept in self.concepts[:2]:
            TileModel.objects.create(
                resourceinstance=concept,
                nodegroup_id=CONCEPT_NAME_NODEGROUP,
                data={
                    CONCEPT_NAME_CONTENT_NODE: f"{concept.name} (de)",
                    CONCEPT_NAME_TYPE_NODE: None,
                    CONCEPT_NAME_LANGUAGE_NODE: "de",
                },
            )

        response = self.client.get(
            reverse("api-lingo-scheme-label-counts", kwargs={"pk": self.scheme.pk})
        )
        self.assertEqual(response.status_code, 200)
        result = json.loads(response.content)

        counts_by_code = {entry["code"]: entry["count"] for entry in result}
        self.assertEqual(counts_by_code["en"], 5)
        self.assertEqual(counts_by_code["de"], 2)
        # Results sorted by count descending
        self.assertEqual(result[0]["code"], "en")
        self.assertEqual(result[1]["code"], "de")

    def test_scheme_label_counts_empty_scheme(self):
        """A scheme with no concepts should return an empty list."""
        empty_scheme = ResourceInstance.objects.create(
            graph_id=SCHEMES_GRAPH_ID, name="Empty Scheme"
        )
        response = self.client.get(
            reverse("api-lingo-scheme-label-counts", kwargs={"pk": empty_scheme.pk})
        )
        self.assertEqual(response.status_code, 200)
        result = json.loads(response.content)
        self.assertEqual(result, [])

    def test_scheme_label_counts_unauthenticated(self):
        """Anonymous users should be able to read scheme label counts when allowed."""
        self.client.logout()
        with self.settings(LINGO_ALLOW_ANONYMOUS_ACCESS=True):
            response = self.client.get(
                reverse(
                    "api-lingo-scheme-label-counts",
                    kwargs={"pk": self.scheme.pk},
                )
            )
        self.assertEqual(response.status_code, 200)

    def test_scheme_label_counts_unauthenticated_denied(self):
        """Anonymous users should be denied when anonymous access is disabled."""
        self.client.logout()
        with self.settings(LINGO_ALLOW_ANONYMOUS_ACCESS=False):
            response = self.client.get(
                reverse(
                    "api-lingo-scheme-label-counts",
                    kwargs={"pk": self.scheme.pk},
                )
            )
        self.assertEqual(response.status_code, 403)

    def test_guide_term_flag_in_concept_tree(self):
        """Concepts with guide term concept type should be flagged in children response."""
        guide_concept = self.concepts[1]  # Concept 2

        # Add a type tile with guide term type
        TileModel.objects.create(
            resourceinstance=guide_concept,
            nodegroup_id=CONCEPT_TYPE_NODEGROUP,
            data={
                CONCEPT_TYPE_NODEID: [
                    {
                        "uri": GUIDE_TERM_URI,
                        "labels": [{"value": "guide term", "language_id": "en"}],
                    }
                ],
            },
        )

        # The shallow tree only returns top concepts; guide_term check is done
        # via the children endpoint for the top concept.
        response = self.client.get(
            reverse(
                "api-concept-children",
                kwargs={"concept_id": self.concepts[0].pk},
            )
        )
        self.assertEqual(response.status_code, 200)
        result = json.loads(response.content)
        children = result["children"]

        # Find Concept 2 in narrower list -- it should be flagged as guide term
        concept_2 = next(
            child for child in children if child["labels"][0]["value"] == "Concept 2"
        )
        self.assertTrue(concept_2["guide_term"])

        # Other narrower concepts should not be guide terms
        for child in children:
            if child["labels"][0]["value"] != "Concept 2":
                self.assertFalse(child["guide_term"])

    def test_guide_term_flag_in_search(self):
        """Guide term flag should appear in search results."""
        guide_concept = self.concepts[2]  # Concept 3

        TileModel.objects.create(
            resourceinstance=guide_concept,
            nodegroup_id=CONCEPT_TYPE_NODEGROUP,
            data={
                CONCEPT_TYPE_NODEID: [
                    {
                        "uri": GUIDE_TERM_URI,
                        "labels": [{"value": "guide term", "language_id": "en"}],
                    }
                ],
            },
        )

        response = self.client.get(
            reverse("api-search"),
            QUERY_STRING="term=Concept 3&maxEditDistance=0",
        )
        result = json.loads(response.content)
        self.assertEqual(len(result["data"]), 1)
        self.assertTrue(result["data"][0]["guide_term"])

        # Non-guide-term concept should be False
        response = self.client.get(
            reverse("api-search"),
            QUERY_STRING="term=Concept 1&maxEditDistance=0",
        )
        result = json.loads(response.content)
        self.assertEqual(len(result["data"]), 1)
        self.assertFalse(result["data"][0]["guide_term"])

    def test_guide_term_flag_default_false(self):
        """Concepts without guide term type should have guide_term=False."""
        response = self.client.get(reverse("api-concepts"))
        result = json.loads(response.content)
        scheme = result["schemes"][0]
        top = scheme["top_concepts"][0]

        self.assertFalse(top["guide_term"])

        # Verify children also have guide_term=False
        children_response = self.client.get(
            reverse(
                "api-concept-children",
                kwargs={"concept_id": self.concepts[0].pk},
            )
        )
        children_result = json.loads(children_response.content)
        for child in children_result["children"]:
            self.assertFalse(child["guide_term"])

    @override_settings(LINGO_ALLOW_ANONYMOUS_ACCESS=True)
    def test_anonymous_can_read_concept_trees(self):
        """Anonymous users should be able to read the concept tree when allowed."""
        self.client.logout()
        response = self.client.get(reverse("api-concepts"))
        self.assertEqual(response.status_code, 200)

    @override_settings(LINGO_ALLOW_ANONYMOUS_ACCESS=True)
    def test_anonymous_can_search(self):
        """Anonymous users should be able to search when allowed."""
        self.client.logout()
        response = self.client.get(reverse("api-search"), QUERY_STRING="term=Concept")
        self.assertEqual(response.status_code, 200)

    @override_settings(LINGO_ALLOW_ANONYMOUS_ACCESS=True)
    def test_anonymous_can_read_edit_log(self):
        """Anonymous users should be able to GET the edit log when allowed."""
        self.client.logout()
        response = self.client.get(
            reverse(
                "api-lingo-edit-log",
                kwargs={"resourceid": self.concepts[0].pk},
            )
        )
        self.assertEqual(response.status_code, 200)

    @override_settings(LINGO_ALLOW_ANONYMOUS_ACCESS=True)
    def test_anonymous_cannot_post_edit_log(self):
        """Anonymous users should not be able to revert resources."""
        self.client.logout()
        response = self.client.post(
            reverse(
                "api-lingo-edit-log",
                kwargs={"resourceid": self.concepts[0].pk},
            ),
            content_type="application/json",
            data=json.dumps({"timestamp": "2024-01-01T00:00:00Z"}),
        )
        self.assertEqual(response.status_code, 403)

    def test_non_editor_cannot_post_edit_log(self):
        """Authenticated non-editors should not be able to revert resources."""
        non_editor = User.objects.create_user(username="noeditor", password="test")
        self.client.force_login(non_editor)
        response = self.client.post(
            reverse(
                "api-lingo-edit-log",
                kwargs={"resourceid": self.concepts[0].pk},
            ),
            content_type="application/json",
            data=json.dumps({"timestamp": "2024-01-01T00:00:00Z"}),
        )
        self.assertEqual(response.status_code, 403)

    @override_settings(LINGO_ALLOW_ANONYMOUS_ACCESS=False)
    def test_anonymous_denied_when_setting_disabled(self):
        """Anonymous users should be denied read access when anonymous access is disabled."""
        self.client.logout()
        response = self.client.get(reverse("api-concepts"))
        self.assertEqual(response.status_code, 403)

    @override_settings(LINGO_ALLOW_ANONYMOUS_ACCESS=False)
    def test_anonymous_search_denied_when_setting_disabled(self):
        """Anonymous users should be denied search access when anonymous access is disabled."""
        self.client.logout()
        response = self.client.get(reverse("api-search"), QUERY_STRING="term=Concept")
        self.assertEqual(response.status_code, 403)


class ConceptBuilderCycleTests(TestCase):
    """Unit tests for cycle handling in ConceptBuilder's hierarchy walks."""

    def _make_builder(self):
        """Return a ConceptBuilder with no DB-loaded data for direct manipulation."""
        return ConceptBuilder(concept_ids=[])

    def test_direct_cycle_does_not_recurse_infinitely(self):
        """A direct A→B→A cycle is detected, a warning is logged, and no paths are returned."""
        builder = self._make_builder()
        concept_a = str(uuid.uuid4())
        concept_b = str(uuid.uuid4())

        builder.broader_concepts[concept_a].add(concept_b)
        builder.broader_concepts[concept_b].add(concept_a)

        with self.assertLogs(
            "arches_lingo.utils.concept_builder", level="WARNING"
        ) as logged:
            paths = builder.find_paths_to_root([concept_a], concept_a)

        self.assertEqual(paths, [])
        self.assertTrue(any("Cycle detected" in msg for msg in logged.output))

    def test_deeper_cycle_does_not_recurse_infinitely(self):
        """A three-node A→B→C→A cycle is detected and no paths are returned."""
        builder = self._make_builder()
        concept_a = str(uuid.uuid4())
        concept_b = str(uuid.uuid4())
        concept_c = str(uuid.uuid4())

        builder.broader_concepts[concept_a].add(concept_b)
        builder.broader_concepts[concept_b].add(concept_c)
        builder.broader_concepts[concept_c].add(concept_a)

        with self.assertLogs(
            "arches_lingo.utils.concept_builder", level="WARNING"
        ) as logged:
            paths = builder.find_paths_to_root([concept_a], concept_a)

        self.assertEqual(paths, [])
        self.assertTrue(any("Cycle detected" in msg for msg in logged.output))

    def test_partial_cycle_still_returns_valid_paths(self):
        """When one parent is cyclic but another leads to a real root, valid paths are still returned."""
        builder = self._make_builder()
        concept_a = str(uuid.uuid4())
        concept_b = str(uuid.uuid4())
        scheme_s = str(uuid.uuid4())

        # A→B (broader), B→A (cycle) plus B is a top concept of scheme_s (valid root)
        builder.broader_concepts[concept_a].add(concept_b)
        builder.broader_concepts[concept_b].add(concept_a)
        builder.schemes_by_top_concept[concept_b].add(scheme_s)

        with self.assertLogs(
            "arches_lingo.utils.concept_builder", level="WARNING"
        ) as logged:
            paths = builder.find_paths_to_root([concept_a], concept_a)

        self.assertEqual(len(paths), 1)
        self.assertEqual(paths[0], [scheme_s, concept_b, concept_a])
        self.assertTrue(any("Cycle detected" in msg for msg in logged.output))

    def test_serializing_children_stops_where_a_cycle_closes(self):
        """A→B→A in `narrower` would recurse until the interpreter gives up."""
        builder = self._make_builder()
        concept_a = str(uuid.uuid4())
        concept_b = str(uuid.uuid4())

        builder.narrower_concepts[concept_a].add(concept_b)
        builder.narrower_concepts[concept_b].add(concept_a)

        serialized = builder.serialize_concept(concept_a)

        self.assertEqual(serialized["narrower"][0]["id"], concept_b)
        # B's only child is A, already on the path, so the subtree ends here.
        self.assertEqual(serialized["narrower"][0]["narrower"], [])

    def test_a_concept_reachable_by_two_paths_is_still_serialized_on_both(self):
        """The guard tracks the path to the node, not every node already seen,
        so polyhierarchy is unaffected."""
        builder = self._make_builder()
        parent = str(uuid.uuid4())
        first_child = str(uuid.uuid4())
        second_child = str(uuid.uuid4())
        shared_grandchild = str(uuid.uuid4())

        builder.narrower_concepts[parent].update({first_child, second_child})
        builder.narrower_concepts[first_child].add(shared_grandchild)
        builder.narrower_concepts[second_child].add(shared_grandchild)

        serialized = builder.serialize_concept(parent)

        grandchild_ids = [
            grandchild["id"]
            for child in serialized["narrower"]
            for grandchild in child["narrower"]
        ]
        self.assertEqual(grandchild_ids, [shared_grandchild, shared_grandchild])

    def test_serializing_children_terminates_on_a_three_concept_cycle(self):
        builder = self._make_builder()
        concept_a = str(uuid.uuid4())
        concept_b = str(uuid.uuid4())
        concept_c = str(uuid.uuid4())

        builder.narrower_concepts[concept_a].add(concept_b)
        builder.narrower_concepts[concept_b].add(concept_c)
        builder.narrower_concepts[concept_c].add(concept_a)

        serialized = builder.serialize_concept(concept_a)

        self.assertEqual(
            serialized["narrower"][0]["narrower"][0]["narrower"],
            [],
        )


class IsGuideTermTileTests(TestCase):
    """Unit tests for ConceptBuilder.is_guide_term_tile static method."""

    def test_guide_term_tile_detected(self):
        tile_data = {
            CONCEPT_TYPE_NODEID: [
                {
                    "uri": GUIDE_TERM_URI,
                    "labels": [{"value": "guide term", "language_id": "en"}],
                }
            ]
        }
        self.assertTrue(ConceptBuilder.is_guide_term_tile(tile_data))

    def test_non_guide_term_tile(self):
        tile_data = {
            CONCEPT_TYPE_NODEID: [
                {
                    "uri": "http://example.com/some-other-type",
                    "labels": [{"value": "other", "language_id": "en"}],
                }
            ]
        }
        self.assertFalse(ConceptBuilder.is_guide_term_tile(tile_data))

    def test_empty_type_data(self):
        self.assertFalse(ConceptBuilder.is_guide_term_tile({}))
        self.assertFalse(ConceptBuilder.is_guide_term_tile({CONCEPT_TYPE_NODEID: None}))
        self.assertFalse(ConceptBuilder.is_guide_term_tile({CONCEPT_TYPE_NODEID: []}))


class PermissionTests(TestCase):
    """Tests for the Lingo Editor permission utilities and LingoUserView."""

    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.get(username="admin")
        cls.regular_user = User.objects.create_user(
            username="regular", password="testpass"
        )
        cls.editor_user = User.objects.create_user(
            username="editor", password="testpass"
        )
        editor_group = Group.objects.get(name=LINGO_EDITOR_GROUP_NAME)
        cls.editor_user.groups.add(editor_group)
        cls.exporter_user = User.objects.create_user(
            username="exporter", password="testpass"
        )
        exporter_group = Group.objects.get(name=LINGO_EXPORTER_GROUP_NAME)
        cls.exporter_user.groups.add(exporter_group)

    def test_is_lingo_exporter_anonymous_user(self):
        anonymous = AnonymousUser()
        self.assertFalse(is_lingo_exporter(anonymous))

    def test_is_lingo_exporter_regular_user(self):
        self.assertFalse(is_lingo_exporter(self.regular_user))

    def test_is_lingo_exporter_exporter_user(self):
        self.assertTrue(is_lingo_exporter(self.exporter_user))

    def test_is_lingo_exporter_editor_user(self):
        self.assertTrue(is_lingo_exporter(self.editor_user))

    def test_is_lingo_exporter_superuser(self):
        self.assertTrue(is_lingo_exporter(self.admin))

    @override_settings(
        LINGO_ALLOW_ANONYMOUS_ACCESS=True, LINGO_ALLOW_ANONYMOUS_EXPORT=True
    )
    def test_is_lingo_exporter_anonymous_user_when_allowed(self):
        anonymous = AnonymousUser()
        self.assertTrue(is_lingo_exporter(anonymous))

    def test_is_lingo_editor_anonymous_user(self):
        anonymous = AnonymousUser()
        self.assertFalse(is_lingo_editor(anonymous))

    def test_is_lingo_editor_regular_user(self):
        self.assertFalse(is_lingo_editor(self.regular_user))

    def test_is_lingo_editor_editor_user(self):
        self.assertTrue(is_lingo_editor(self.editor_user))

    def test_is_lingo_editor_superuser(self):
        self.assertTrue(is_lingo_editor(self.admin))

    def test_lingo_user_view_anonymous(self):
        response = self.client.get(reverse("api-lingo-user"))
        result = json.loads(response.content)
        self.assertTrue(result["is_anonymous"])
        self.assertFalse(result["is_lingo_editor"])
        self.assertFalse(result["is_lingo_exporter"])
        self.assertFalse(result["is_staff"])
        self.assertNotIn("allow_anonymous_access", result)

    def test_lingo_user_view_regular_user(self):
        self.client.force_login(self.regular_user)
        response = self.client.get(reverse("api-lingo-user"))
        result = json.loads(response.content)
        self.assertFalse(result["is_anonymous"])
        self.assertFalse(result["is_lingo_editor"])
        self.assertFalse(result["is_lingo_exporter"])
        self.assertFalse(result["is_staff"])
        self.assertEqual(result["username"], "regular")

    def test_lingo_user_view_exporter(self):
        self.client.force_login(self.exporter_user)
        response = self.client.get(reverse("api-lingo-user"))
        result = json.loads(response.content)
        self.assertFalse(result["is_anonymous"])
        self.assertFalse(result["is_lingo_editor"])
        self.assertTrue(result["is_lingo_exporter"])
        self.assertEqual(result["username"], "exporter")

    def test_lingo_user_view_editor(self):
        self.client.force_login(self.editor_user)
        response = self.client.get(reverse("api-lingo-user"))
        result = json.loads(response.content)
        self.assertFalse(result["is_anonymous"])
        self.assertTrue(result["is_lingo_editor"])
        self.assertFalse(result["is_staff"])
        self.assertEqual(result["username"], "editor")

    def test_lingo_user_view_admin(self):
        self.client.force_login(self.admin)
        response = self.client.get(reverse("api-lingo-user"))
        result = json.loads(response.content)
        self.assertFalse(result["is_anonymous"])
        self.assertTrue(result["is_staff"])

    @override_settings(LINGO_ALLOW_ANONYMOUS_ACCESS=True)
    def test_app_settings_view_anonymous_access_enabled(self):
        response = self.client.get(reverse("api-lingo-settings"))
        result = json.loads(response.content)
        self.assertTrue(result["allow_anonymous_access"])

    @override_settings(LINGO_ALLOW_ANONYMOUS_ACCESS=False)
    def test_app_settings_view_anonymous_access_disabled(self):
        response = self.client.get(reverse("api-lingo-settings"))
        result = json.loads(response.content)
        self.assertFalse(result["allow_anonymous_access"])

    @override_settings(ACCESSIBILITY_MODE=True)
    def test_app_settings_view_accessibility_mode(self):
        response = self.client.get(reverse("api-lingo-settings"))
        result = json.loads(response.content)
        self.assertTrue(result["accessibility_mode"])

    @override_settings(LANGUAGE_CODE="de")
    def test_app_settings_view_language_code(self):
        response = self.client.get(reverse("api-lingo-settings"))
        result = json.loads(response.content)
        self.assertEqual(result["language_code"], "de")


class ConceptResourceViewTests(ViewTests):
    """Tests for ConceptResourceView — verifies the optimized SQL path via SearchResultSet."""

    def test_browse_returns_all_concepts_alphabetically(self):
        response = self.client.get(reverse("api-lingo-concept-resources"))
        result = json.loads(response.content)
        self.assertEqual(result["total_results"], 5)

    def test_term_search_returns_matching_concepts(self):
        cases = (
            ["term=Concept 1", 5],
            ["term=Concept 1&maxEditDistance=0", 1],
            ["term=Con&maxEditDistance=0", 5],
        )
        for query, expected_count in cases:
            with self.subTest(query=query):
                response = self.client.get(
                    reverse("api-lingo-concept-resources"), QUERY_STRING=query
                )
                result = json.loads(response.content)
                self.assertEqual(result["total_results"], expected_count, result)

    def test_scheme_filter_restricts_results_to_scheme(self):
        response = self.client.get(
            reverse("api-lingo-concept-resources"),
            QUERY_STRING=f"scheme={self.scheme.pk}",
        )
        result = json.loads(response.content)
        self.assertEqual(result["total_results"], 5)

    def test_scheme_filter_with_unknown_scheme_returns_no_results(self):
        unknown_scheme_id = str(uuid.uuid4())
        response = self.client.get(
            reverse("api-lingo-concept-resources"),
            QUERY_STRING=f"scheme={unknown_scheme_id}",
        )
        result = json.loads(response.content)
        self.assertEqual(result["total_results"], 0)

    def test_exclude_removes_specified_concept_from_results(self):
        excluded_concept_id = str(self.concepts[0].pk)
        response = self.client.get(
            reverse("api-lingo-concept-resources"),
            QUERY_STRING=f"term=Concept&maxEditDistance=0&exclude={excluded_concept_id}",
        )
        result = json.loads(response.content)
        self.assertEqual(result["total_results"], 4)
        returned_ids = [concept["id"] for concept in result["data"]]
        self.assertNotIn(excluded_concept_id, returned_ids)

    def test_invalid_term_returns_bad_request(self):
        with self.assertLogs("django.request", level="WARNING"):
            response = self.client.get(
                reverse("api-lingo-concept-resources"),
                QUERY_STRING="term=" + ("!" * 256),
            )
        self.assertEqual(response.status_code, HTTPStatus.BAD_REQUEST)
