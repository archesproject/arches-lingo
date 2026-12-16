import importlib

from django.apps import apps
from django.db import connection
from django.test import TestCase

from arches.app.models.graph import Graph
from arches.app.models.models import Node, PublishedGraph

from arches_lingo.const import CONCEPTS_GRAPH_ID

from tests.tests import SchemeWithConceptsTestCase

# these tests can be run from the command line via
# python manage.py test tests.test_remove_empty_node_default_values --settings="tests.test_settings"

migration = importlib.import_module(
    "arches_lingo.migrations.0025_remove_empty_node_default_values"
)


class RemoveEmptyNodeDefaultValuesTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        SchemeWithConceptsTestCase.load_ontology()
        SchemeWithConceptsTestCase.load_graphs()
        concept_nodes = Node.objects.filter(graph_id=CONCEPTS_GRAPH_ID)
        cls.default_values_by_nodeid = {
            concept_nodes.filter(datatype="date").first().pk: "",
            concept_nodes.filter(datatype="string")
            .first()
            .pk: {"en": {"direction": "ltr", "value": ""}},
            concept_nodes.get(alias="type")
            .pk: concept_nodes.get(alias="type")
            .config["defaultValue"],
        }
        for nodeid, default_value in cls.default_values_by_nodeid.items():
            node = Node.objects.get(pk=nodeid)
            node.config = {**(node.config or {}), "defaultValue": default_value}
            node.save()
        Graph.objects.get(pk=CONCEPTS_GRAPH_ID).publish()

    def published_node_configs_by_nodeid(self):
        published_graph = PublishedGraph.objects.filter(
            publication_id=Graph.objects.get(pk=CONCEPTS_GRAPH_ID).publication_id
        ).first()
        return {
            node["nodeid"]: node["config"]
            for node in published_graph.serialized_graph["nodes"]
        }

    def test_empty_default_values_are_removed_and_real_ones_kept(self):
        with connection.schema_editor() as schema_editor:
            migration.remove_empty_node_default_values(apps, schema_editor)

        node_configs_by_nodeid = {
            str(node.pk): node.config
            for node in Node.objects.filter(pk__in=self.default_values_by_nodeid)
        }
        published_node_configs_by_nodeid = self.published_node_configs_by_nodeid()
        *empty_nodeids, type_nodeid = (
            str(nodeid) for nodeid in self.default_values_by_nodeid
        )
        for configs_by_nodeid in (
            node_configs_by_nodeid,
            published_node_configs_by_nodeid,
        ):
            for nodeid in empty_nodeids:
                self.assertNotIn("defaultValue", configs_by_nodeid[nodeid])
            self.assertIsNotNone(configs_by_nodeid[type_nodeid]["defaultValue"])
