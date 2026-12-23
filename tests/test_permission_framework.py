import json
from http import HTTPStatus

from django.contrib.auth.models import Group, User
from django.db import connection
from django.test import SimpleTestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from arches.app.models.models import (
    GraphModel,
    Node,
    NodeGroup,
    ResourceInstance,
    TileModel,
)
from arches.app.models.resource import Resource
from arches.app.search.mappings import RESOURCES_INDEX
from arches.app.search.search_engine_factory import SearchEngineInstance
from arches.app.utils import permission_backend

from arches_lingo.checks import (
    ARCHES_DEFAULT_DENY_PERMISSION_FRAMEWORK,
    check_permission_framework,
)
from arches_lingo.const import (
    CONCEPT_NAME_NODEGROUP,
    CONCEPTS_GRAPH_ID,
    LINGO_ADMIN_GROUP_NAME,
    LINGO_EDITOR_GROUP_NAME,
    LINGO_GRAPH_IDS,
)
from arches_lingo.permissions.lingo_default_deny import (
    LingoDefaultDenyPermissionFramework,
)
from arches_lingo.utils.concept_lifecycle import (
    LOCKED_STATE_ID,
    PUBLISHED_STATE_ID,
)
from tests.tests import SchemeWithConceptsTestCase

# These tests can be run from the command line via:
# python manage.py test tests.test_permission_framework --settings="tests.test_settings"


class PermissionFrameworkCheckTests(SimpleTestCase):
    def test_check_warns_about_the_arches_default_deny_framework(self):
        for permission_framework, expected_ids in [
            (ARCHES_DEFAULT_DENY_PERMISSION_FRAMEWORK, ["arches_lingo.W003"]),
            ("lingo_default_deny.LingoDefaultDenyPermissionFramework", []),
        ]:
            with (
                self.subTest(permission_framework=permission_framework),
                override_settings(PERMISSION_FRAMEWORK=permission_framework),
            ):
                warnings = check_permission_framework(None)
                self.assertEqual([warning.id for warning in warnings], expected_ids)


class LingoDefaultDenyPermissionFrameworkTests(SchemeWithConceptsTestCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.framework = LingoDefaultDenyPermissionFramework()
        cls.concept = cls.concepts[0]
        cls.editor = User.objects.create_user("lingo_editor")
        cls.editor.groups.add(Group.objects.get(name=LINGO_EDITOR_GROUP_NAME))
        cls.core_and_lingo_editor = User.objects.create_user("core_and_lingo_editor")
        cls.core_and_lingo_editor.groups.add(
            *Group.objects.filter(name__in=[LINGO_EDITOR_GROUP_NAME, "Resource Editor"])
        )
        cls.reader = User.objects.create_user("lingo_reader")
        cls.anonymous_user = User.objects.get(username="anonymous")

        other_graph = GraphModel.objects.create(
            name="Other application's model", isresource=True
        )
        cls.other_resource = ResourceInstance.objects.create(graph=other_graph)
        cls.reader_owned_resource = ResourceInstance.objects.create(
            graph=other_graph, principaluser=cls.reader
        )

    def get_readable_resources(self, user):
        return set(
            self.framework.filter_resource_queryset(
                user, ResourceInstance.objects.all()
            )
        )

    def test_project_setting_resolves_to_the_framework(self):
        self.assertIsInstance(
            permission_backend._get_permission_framework(),
            LingoDefaultDenyPermissionFramework,
        )

    def test_lingo_resources_follow_lingo_groups(self):
        for user, anonymous_access, can_read, can_edit in [
            (self.editor, False, True, True),
            (self.reader, False, True, False),
            (self.anonymous_user, False, False, False),
            (self.anonymous_user, True, True, False),
        ]:
            with (
                self.subTest(user=user.username, anonymous_access=anonymous_access),
                override_settings(LINGO_ALLOW_ANONYMOUS_ACCESS=anonymous_access),
            ):
                self.assertEqual(
                    self.framework.user_can_read_resource(user, resource=self.concept),
                    can_read,
                )
                self.assertEqual(
                    self.framework.user_can_edit_resource(user, resource=self.concept),
                    can_edit,
                )
                self.assertEqual(
                    self.framework.user_can_delete_resource(
                        user, resource=self.concept
                    ),
                    can_edit,
                )
                self.assertEqual(
                    self.concept in self.get_readable_resources(user), can_read
                )

    def test_lingo_nodegroups_follow_lingo_groups_unless_restricted(self):
        concept_labels = NodeGroup.objects.get(pk=CONCEPT_NAME_NODEGROUP)
        other_nodegroup = NodeGroup.objects.create()
        Node.objects.create(
            pk=other_nodegroup.pk,
            graph=self.other_resource.graph,
            nodegroup=other_nodegroup,
            name="Other node",
            datatype="semantic",
            istopnode=False,
        )
        for user, permission, nodegroup, expected in [
            (self.editor, "read_nodegroup", concept_labels, True),
            (self.editor, "models.write_nodegroup", concept_labels, True),
            (self.reader, "read_nodegroup", concept_labels, True),
            (self.reader, "write_nodegroup", concept_labels, False),
            (self.editor, "read_nodegroup", other_nodegroup, False),
        ]:
            with self.subTest(user=user.username, permission=permission):
                self.assertEqual(user.has_perm(permission, nodegroup), expected)

        self.framework.assign_perm(
            "no_access_to_nodegroup", self.reader, concept_labels
        )
        self.assertFalse(self.reader.has_perm("read_nodegroup", concept_labels))

    def test_checking_many_nodegroups_looks_up_lingo_nodegroups_once(self):
        nodegroups = NodeGroup.objects.filter(node__graph_id=CONCEPTS_GRAPH_ID)
        nodegroups = list(nodegroups.distinct()[:5])
        with CaptureQueriesContext(connection) as captured_queries:
            for nodegroup in nodegroups:
                self.assertTrue(self.reader.has_perm("read_nodegroup", nodegroup))
        node_queries = [
            query for query in captured_queries if 'FROM "nodes"' in query["sql"]
        ]
        self.assertEqual(len(node_queries), 1)

    def test_editors_edits_to_lingo_resources_are_not_provisional(self):
        label = TileModel.objects.get(
            resourceinstance=self.concept, nodegroup_id=CONCEPT_NAME_NODEGROUP
        )
        self.client.force_login(self.editor)
        response = self.client.delete(
            reverse(
                "api-lingo-tile",
                kwargs={
                    "graph": "concept",
                    "nodegroup_alias": "appellative_status",
                    "pk": label.pk,
                },
            )
        )
        self.assertEqual(response.status_code, HTTPStatus.NO_CONTENT)
        for user, resource, expected in [
            (self.editor, self.concept, True),
            (self.reader, self.concept, False),
            (self.editor, self.other_resource, False),
        ]:
            with self.subTest(user=user.username, resource=resource):
                self.assertEqual(
                    self.framework.user_is_resource_reviewer(user, resource=resource),
                    expected,
                )

    def test_only_lingo_admins_can_unlock_through_core(self):
        lingo_admin = User.objects.create_user("lingo_admin")
        lingo_admin.groups.add(
            *Group.objects.filter(
                name__in=[LINGO_ADMIN_GROUP_NAME, LINGO_EDITOR_GROUP_NAME]
            )
        )
        ResourceInstance.objects.filter(pk=self.scheme.pk).update(
            resource_instance_lifecycle_state_id=LOCKED_STATE_ID
        )
        for user, expected_status in [
            (self.editor, HTTPStatus.FORBIDDEN),
            (lingo_admin, HTTPStatus.OK),
        ]:
            with self.subTest(user=user.username):
                self.client.force_login(user)
                response = self.client.post(
                    reverse(
                        "api_resource_instance_lifecycle_state",
                        kwargs={"resourceid": self.scheme.pk},
                    ),
                    data=json.dumps(str(PUBLISHED_STATE_ID)),
                    content_type="application/json",
                )
                self.assertEqual(response.status_code, expected_status)

    def test_lingo_access_is_not_a_default_in_the_core_permissions_tab(self):
        self.assertEqual(
            self.framework.get_default_permissions(self.reader, self.concept), []
        )
        self.assertFalse(
            self.framework.get_user_perms(self.reader, self.concept).exists()
        )

    def test_core_search_returns_lingo_resources(self):
        self.framework.assign_perm("view_resourceinstance", self.reader, self.concept)
        Resource.objects.get(pk=self.concept.pk).index()
        self.addCleanup(
            SearchEngineInstance.delete, index=RESOURCES_INDEX, id=str(self.concept.pk)
        )
        SearchEngineInstance.refresh(index=RESOURCES_INDEX)
        for user in (self.admin, self.editor, self.reader):
            with self.subTest(user=user.username):
                self.client.force_login(user)
                # Other tests leave resources in the index, so ask for this one.
                response = self.client.get(
                    reverse("search_results"), {"id": str(self.concept.pk)}
                )
                self.assertEqual(response.status_code, HTTPStatus.OK)
                [search_result] = response.json()["results"]["hits"]["hits"]
                self.assertIs(search_result["can_read"], True)

    def test_other_resources_stay_denied(self):
        for user in (self.editor, self.reader):
            with self.subTest(user=user.username):
                self.assertFalse(
                    self.framework.user_can_read_resource(
                        user, resource=self.other_resource
                    )
                )
                self.assertNotIn(self.other_resource, self.get_readable_resources(user))
        self.assertIn(
            self.reader_owned_resource, self.get_readable_resources(self.reader)
        )

    def test_only_editors_get_lingo_resources_for_edit_permissions(self):
        for user, expected_count in [(self.editor, 1), (self.reader, 0)]:
            with self.subTest(user=user.username):
                editable_resources = self.framework.filter_resource_queryset(
                    user,
                    ResourceInstance.objects.filter(pk=self.concept.pk),
                    permission="models.change_resourceinstance",
                )
                self.assertEqual(editable_resources.count(), expected_count)

    def test_allowed_instances_are_limited_to_the_requested_resources(self):
        requested_resource_ids = [str(self.concept.pk), str(self.other_resource.pk)]
        self.assertEqual(
            self.framework.get_allowed_instances(
                self.reader, resources=requested_resource_ids
            ),
            [str(self.concept.pk)],
        )
        self.assertIn(
            str(self.reader_owned_resource.pk),
            self.framework.get_allowed_instances(self.reader),
        )

    def test_search_filter_adds_lingo_graphs_for_readers_only(self):
        lingo_graphs_clause = {"terms": {"graph_id": LINGO_GRAPH_IDS}}
        for user, expected in [(self.reader, True), (self.anonymous_user, False)]:
            with self.subTest(user=user.username):
                search_filter = self.framework.get_permission_search_filter(user).dsl
                # Top-level "should" clauses would be pooled with the search's own.
                self.assertEqual(search_filter["bool"]["should"], [])
                permitted = search_filter["bool"]["filter"][0]["bool"]["should"]
                self.assertEqual(lingo_graphs_clause in permitted, expected)

    def test_search_results_show_what_each_user_can_do(self):
        lingo_result = {"_source": {"graph_id": CONCEPTS_GRAPH_ID}}
        other_result = {"_source": {"graph_id": str(self.other_resource.graph_id)}}
        for user, search_result, can_read, can_edit in [
            (self.core_and_lingo_editor, lingo_result, True, True),
            (self.editor, lingo_result, True, False),
            (self.reader, lingo_result, True, False),
            (self.core_and_lingo_editor, other_result, False, False),
        ]:
            with self.subTest(user=user.username, search_result=search_result):
                search_ui_permissions = self.framework.get_search_ui_permissions(
                    user, search_result, groups=[]
                )
                self.assertEqual(bool(search_ui_permissions["can_read"]), can_read)
                self.assertEqual(bool(search_ui_permissions["can_edit"]), can_edit)
