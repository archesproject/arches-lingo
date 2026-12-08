from django.urls import reverse

from arches.app.models.models import EditLog, ResourceInstance
from arches.app.models.resource import Resource
from arches.app.search.mappings import RESOURCES_INDEX
from arches.app.search.search_engine_factory import SearchEngineInstance
from arches.app.utils.index_database import index_resources_using_singleprocessing

from arches_lingo.utils.concept_lifecycle import (
    DRAFT_STATE_ID,
    STRATEGY_REPARENT_TO_SURVIVOR,
)
from arches_lingo.utils.concept_merge.service import merge_concepts
from tests.tests import SchemeWithConceptsTestCase

# These tests can be run from the command line via:
# python manage.py test tests.test_search_index_sync --settings="tests.test_settings"


class SearchIndexSyncTests(SchemeWithConceptsTestCase):
    def setUp(self):
        super().setUp()
        ResourceInstance.objects.filter(
            pk__in=[self.scheme.pk, *self.concept_ids(self.concepts)]
        ).update(resource_instance_lifecycle_state_id=DRAFT_STATE_ID)

    def concept_ids(self, concepts):
        return {str(concept.pk) for concept in concepts}

    def index(self, concepts):
        index_resources_using_singleprocessing(
            Resource.objects.filter(pk__in=self.concept_ids(concepts)), quiet=True
        )

    def indexed_document(self, concept):
        SearchEngineInstance.refresh(index=RESOURCES_INDEX)
        return SearchEngineInstance.search(index=RESOURCES_INDEX, id=[str(concept.pk)])[
            "docs"
        ][0]

    def logged_resource_ids(self, edit_type):
        return set(
            EditLog.objects.filter(
                edittype=edit_type, userid=str(self.admin.pk)
            ).values_list("resourceinstanceid", flat=True)
        )

    def test_deleted_concept_and_children_leave_the_index_and_the_edit_log_records_them(
        self,
    ):
        deleted_concepts = self.concepts[1:]
        self.index(deleted_concepts)

        response = self.client.delete(
            reverse("api-concept-delete", kwargs={"pk": deleted_concepts[0].pk}),
            QUERY_STRING="strategy=delete_children",
        )

        self.assertEqual(response.status_code, 200)
        for concept in deleted_concepts:
            self.assertFalse(self.indexed_document(concept)["found"])
        self.assertEqual(
            self.logged_resource_ids("delete"), self.concept_ids(deleted_concepts)
        )

    def test_draft_deleted_by_a_merge_leaves_the_index(self):
        survivor, absorbed = self.concepts[3], self.concepts[4]
        absorbed_id = str(absorbed.pk)
        self.index([absorbed])

        merge_concepts(
            survivor,
            absorbed,
            {
                "delete_absorbed_concept": True,
                "retirement_strategy": STRATEGY_REPARENT_TO_SURVIVOR,
            },
            self.admin,
        )

        self.assertFalse(
            self.indexed_document(ResourceInstance(pk=absorbed_id))["found"]
        )
        self.assertEqual(self.logged_resource_ids("delete"), {absorbed_id})
