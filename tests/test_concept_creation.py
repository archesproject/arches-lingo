from django.urls import reverse

from arches_lingo.const import DEFAULT_CONCEPT_TYPE_URI

from tests.tests import SchemeWithConceptsTestCase

# these tests can be run from the command line via
# python manage.py test tests.test_concept_creation --settings="tests.test_settings"


class NewConceptTypeTests(SchemeWithConceptsTestCase):
    def test_blank_concept_type_tile_defaults_to_concept(self):
        response = self.client.get(
            reverse(
                "arches_querysets:api-tile-blank",
                kwargs={"graph": "concept", "nodegroup_alias": "type"},
            )
        )

        self.assertEqual(response.status_code, 200)
        concept_type = response.json()["aliased_data"]["type"]["node_value"]
        self.assertEqual(
            [reference["uri"] for reference in concept_type],
            [DEFAULT_CONCEPT_TYPE_URI],
        )
