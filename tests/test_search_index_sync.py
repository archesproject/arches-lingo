from types import SimpleNamespace
from unittest.mock import patch

from django.urls import reverse

from arches.app.models.models import (
    EditLog,
    ResourceInstance,
    ResourceInstanceLifecycleState,
    TileModel,
)
from arches.app.models.resource import Resource
from arches.app.search.mappings import RESOURCES_INDEX
from arches.app.search.search_engine_factory import SearchEngineInstance
from arches.app.utils.index_database import index_resources_using_singleprocessing

from arches_lingo.const import (
    CLASSIFICATION_STATUS_ASCRIBED_CLASSIFICATION_NODEID,
    CLASSIFICATION_STATUS_NODEGROUP,
    CONCEPTS_GRAPH_ID,
)
from arches_lingo.functions.update_concept_lifecycle_states_for_scheme import (
    UpdateConceptLifecycleStatesForScheme,
)
from arches_lingo.utils.concept_lifecycle import (
    DRAFT_STATE_ID,
    EDITING_STATE_ID,
    PUBLISHED_STATE_ID,
    RETIRED_STATE_ID,
    STRATEGY_REPARENT_TO_SURVIVOR,
)
from arches_lingo.utils.concept_merge.service import merge_concepts
from tests.tests import SchemeWithConceptsTestCase

# These tests can be run from the command line via:
# python manage.py test tests.test_search_index_sync --settings="tests.test_settings"

LIFECYCLE_STATE_CHANGE = "update_resource_instance_lifecycle_state"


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

    def create_concept_under(self, *parents):
        concept = ResourceInstance.objects.create(
            graph_id=CONCEPTS_GRAPH_ID,
            resource_instance_lifecycle_state_id=DRAFT_STATE_ID,
        )
        TileModel.objects.create(
            resourceinstance=concept,
            nodegroup_id=CLASSIFICATION_STATUS_NODEGROUP,
            data={
                CLASSIFICATION_STATUS_ASCRIBED_CLASSIFICATION_NODEID: [
                    {"resourceId": str(parent.pk)} for parent in parents
                ]
            },
        )
        return concept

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

    def test_publishing_a_scheme_reindexes_its_concepts_and_logs_each_change(self):
        self.index(self.concepts)

        with self.captureOnCommitCallbacks(execute=True):
            UpdateConceptLifecycleStatesForScheme().on_update_lifecycle_state(
                self.scheme,
                current_state=ResourceInstanceLifecycleState.objects.get(
                    pk=DRAFT_STATE_ID
                ),
                new_state=ResourceInstanceLifecycleState.objects.get(
                    pk=PUBLISHED_STATE_ID
                ),
                request=SimpleNamespace(user=self.admin),
                context=None,
            )

        for concept in self.concepts:
            self.assertEqual(
                self.indexed_document(concept)["_source"][
                    "resource_instance_lifecycle_state_id"
                ],
                str(PUBLISHED_STATE_ID),
            )
        self.assertEqual(
            self.logged_resource_ids(LIFECYCLE_STATE_CHANGE),
            self.concept_ids(self.concepts),
        )

    @patch("arches_lingo.utils.concept_lifecycle.update_search_index")
    def test_retiring_with_children_keeps_children_that_have_another_active_parent(
        self, mock_update_search_index
    ):
        retiring_concept = self.concepts[1]
        only_child = self.create_concept_under(retiring_concept)
        grandchild = self.create_concept_under(only_child)

        self.client.post(
            reverse("api-concept-retire", kwargs={"pk": retiring_concept.pk}),
            QUERY_STRING="strategy=delete_children",
        )

        retired_ids = self.concept_ids([retiring_concept, only_child, grandchild])
        self.assertEqual(
            set(
                str(concept_id)
                for concept_id in ResourceInstance.objects.filter(
                    resource_instance_lifecycle_state_id=RETIRED_STATE_ID
                ).values_list("pk", flat=True)
            ),
            retired_ids,
        )
        self.assertEqual(self.logged_resource_ids(LIFECYCLE_STATE_CHANGE), retired_ids)
        self.assertEqual(
            mock_update_search_index.call_args.kwargs["changed_resource_ids"],
            retired_ids,
        )

    @patch("arches_lingo.utils.concept_lifecycle.update_search_index")
    def test_unretiring_a_scheme_reindexes_the_unretired_concepts(
        self, mock_update_search_index
    ):
        retired_concepts = [self.concepts[0], self.concepts[4]]
        ResourceInstance.objects.filter(
            pk__in=self.concept_ids(retired_concepts)
        ).update(resource_instance_lifecycle_state_id=RETIRED_STATE_ID)

        self.client.post(
            reverse("api-scheme-unretire-concepts", kwargs={"pk": self.scheme.pk})
        )

        self.assertEqual(
            ResourceInstance.objects.filter(
                resource_instance_lifecycle_state_id=EDITING_STATE_ID
            ).count(),
            2,
        )
        self.assertEqual(
            mock_update_search_index.call_args.kwargs["changed_resource_ids"],
            self.concept_ids(retired_concepts),
        )
