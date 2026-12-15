import json
import threading
from http import HTTPStatus
from io import StringIO

from django.core.management import call_command
from django.db import OperationalError, connection, transaction

from django.contrib.auth.models import User
from django.urls import reverse

from arches.app.models.models import ResourceIdentifier, ResourceInstance, TileModel

from arches_lingo.const import (
    CONCEPTS_GRAPH_ID,
    CONCEPTS_PART_OF_SCHEME_NODEGROUP_ID,
    SCHEME_IDENTIFIER_CONTENT_NODE,
    SCHEME_IDENTIFIER_NODEGROUP,
    SCHEMES_GRAPH_ID,
    IDENTIFIER_SOURCE,
)
from arches_lingo.functions.update_concept_lifecycle_states_for_scheme import (
    ACTIVE_RESOURCE_INSTANCE_LIFECYCLE_STATE_ID,
)
from arches_lingo.utils.concept_lifecycle import DRAFT_STATE_ID
from arches_lingo.utils.identifier_resolution import (
    lock_scheme_identifier,
    resolve_scheme_identifier,
    validated_scheme_identifier,
)

from tests.tests import SchemeWithConceptsTestCase


class IdentifierResolveViewTests(SchemeWithConceptsTestCase):
    """Two schemes whose concepts share identifier "1", as the per-scheme
    concept identifier counter produces."""

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.first_concept = cls.concepts[0]
        cls.other_scheme = ResourceInstance.objects.create(
            graph_id=SCHEMES_GRAPH_ID, name="Other Scheme"
        )
        cls.other_scheme_concept = ResourceInstance.objects.create(
            graph_id=CONCEPTS_GRAPH_ID, name="Other Scheme Concept"
        )
        TileModel.objects.create(
            resourceinstance=cls.other_scheme_concept,
            nodegroup_id=CONCEPTS_PART_OF_SCHEME_NODEGROUP_ID,
            data={
                CONCEPTS_PART_OF_SCHEME_NODEGROUP_ID: [
                    {"resourceId": str(cls.other_scheme.pk)}
                ]
            },
        )

        for resource, identifier in [
            (cls.scheme, "test-scheme"),
            (cls.other_scheme, "other-scheme"),
            (cls.first_concept, "1"),
            (cls.other_scheme_concept, "1"),
            (cls.concepts[1], "2"),
        ]:
            ResourceIdentifier.objects.create(
                resourceid=resource,
                identifier=identifier,
                source=IDENTIFIER_SOURCE,
            )

    def setUp(self):
        self.client.force_login(self.admin)

    def resolve_concept(self, scheme_identifier, concept_identifier):
        return self.client.get(
            reverse(
                "api-lingo-concept-resolve",
                kwargs={
                    "scheme_identifier": scheme_identifier,
                    "concept_identifier": concept_identifier,
                },
            )
        )

    def assert_resolves_to(self, response, resource):
        self.assertEqual(response.status_code, HTTPStatus.OK)
        self.assertEqual(
            json.loads(response.content)["resourceinstanceid"], str(resource.pk)
        )

    def test_shared_concept_identifier_resolves_within_each_scheme(self):
        self.assert_resolves_to(
            self.resolve_concept("test-scheme", "1"), self.first_concept
        )
        self.assert_resolves_to(
            self.resolve_concept("other-scheme", "1"), self.other_scheme_concept
        )

    def test_concept_from_another_scheme_is_not_found(self):
        response = self.resolve_concept("other-scheme", "2")
        self.assertEqual(response.status_code, HTTPStatus.NOT_FOUND)

    def test_draft_concept_resolves_only_for_editors(self):
        ResourceInstance.objects.filter(pk=self.first_concept.pk).update(
            resource_instance_lifecycle_state_id=DRAFT_STATE_ID
        )
        self.assert_resolves_to(
            self.resolve_concept("test-scheme", "1"), self.first_concept
        )

        self.client.force_login(User.objects.create_user(username="viewer"))
        response = self.resolve_concept("test-scheme", "1")
        self.assertEqual(response.status_code, HTTPStatus.NOT_FOUND)

    def test_dereference_serializes_the_concept_in_the_named_scheme(self):
        response = self.client.get(
            reverse(
                "concept-by-identifier",
                kwargs={
                    "scheme_identifier": "other-scheme",
                    "concept_identifier": "1",
                },
            ),
            HTTP_ACCEPT="text/turtle",
        )
        self.assertEqual(response.status_code, HTTPStatus.OK)
        serialized_concept = response.content.decode()
        self.assertIn(str(self.other_scheme_concept.pk), serialized_concept)
        self.assertNotIn(str(self.first_concept.pk), serialized_concept)


class SchemeIdentifierUniquenessTests(SchemeWithConceptsTestCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.other_scheme = ResourceInstance.objects.create(
            graph_id=SCHEMES_GRAPH_ID, name="Other Scheme"
        )
        for resource, identifier in [
            (cls.scheme, "test-scheme"),
            (cls.other_scheme, "other-scheme"),
            (cls.concepts[0], "1"),
        ]:
            ResourceIdentifier.objects.create(
                resourceid=resource,
                identifier=identifier,
                source=IDENTIFIER_SOURCE,
            )

    def setUp(self):
        self.client.force_login(self.admin)

    def save_scheme_identifier(self, scheme, identifier):
        return self.client.post(
            reverse(
                "api-scheme-identifier",
                kwargs={"scheme_resource_instance_id": str(scheme.pk)},
            ),
            data={"identifier": identifier},
            content_type="application/json",
        )

    def scheme_identifier_of(self, scheme):
        return ResourceIdentifier.objects.get(
            resourceid=scheme, source=IDENTIFIER_SOURCE
        ).identifier

    def test_identifier_used_by_another_scheme_is_rejected(self):
        tiles_before = TileModel.objects.filter(
            resourceinstance=self.scheme, nodegroup_id=SCHEME_IDENTIFIER_NODEGROUP
        ).count()

        response = self.save_scheme_identifier(self.scheme, "other-scheme")

        self.assertEqual(response.status_code, HTTPStatus.CONFLICT)
        self.assertIn("other-scheme", json.loads(response.content)["message"])
        self.assertEqual(self.scheme_identifier_of(self.scheme), "test-scheme")
        self.assertEqual(self.scheme_identifier_of(self.other_scheme), "other-scheme")
        self.assertEqual(
            TileModel.objects.filter(
                resourceinstance=self.scheme,
                nodegroup_id=SCHEME_IDENTIFIER_NODEGROUP,
            ).count(),
            tiles_before,
        )

    def test_scheme_can_keep_its_own_identifier(self):
        response = self.save_scheme_identifier(self.scheme, "test-scheme")

        self.assertEqual(response.status_code, HTTPStatus.OK)
        self.assertEqual(self.scheme_identifier_of(self.scheme), "test-scheme")

    def test_unused_identifier_is_saved(self):
        response = self.save_scheme_identifier(self.scheme, "brand-new")

        self.assertEqual(response.status_code, HTTPStatus.OK)
        self.assertEqual(self.scheme_identifier_of(self.scheme), "brand-new")

    def test_case_variant_of_another_schemes_identifier_is_rejected(self):
        response = self.save_scheme_identifier(self.scheme, "OTHER-Scheme")

        self.assertEqual(response.status_code, HTTPStatus.CONFLICT)
        self.assertEqual(self.scheme_identifier_of(self.scheme), "test-scheme")

    def test_identifier_is_stored_trimmed(self):
        response = self.save_scheme_identifier(self.scheme, "  brand-new ")

        self.assertEqual(response.status_code, HTTPStatus.OK)
        self.assertEqual(self.scheme_identifier_of(self.scheme), "brand-new")

    def test_identifier_that_is_not_a_slug_is_rejected(self):
        for invalid_identifier in ["zz review/x", "   "]:
            with self.subTest(invalid_identifier):
                response = self.save_scheme_identifier(self.scheme, invalid_identifier)

                self.assertEqual(response.status_code, HTTPStatus.BAD_REQUEST)
                self.assertEqual(self.scheme_identifier_of(self.scheme), "test-scheme")

    def test_publish_rejects_a_tile_identifier_that_another_scheme_uses(self):
        ResourceIdentifier.objects.filter(resourceid=self.scheme).delete()
        TileModel.objects.update_or_create(
            resourceinstance=self.scheme,
            nodegroup_id=SCHEME_IDENTIFIER_NODEGROUP,
            defaults={"data": {SCHEME_IDENTIFIER_CONTENT_NODE: "Other-Scheme"}},
        )

        state_before = ResourceInstance.objects.get(
            pk=self.scheme.pk
        ).resource_instance_lifecycle_state_id
        concept_states_before = {
            concept.pk: concept.resource_instance_lifecycle_state_id
            for concept in ResourceInstance.objects.filter(
                pk__in=[concept.pk for concept in self.concepts]
            )
        }

        response = self.client.post(
            reverse(
                "api_resource_instance_lifecycle_state",
                kwargs={"resourceid": str(self.scheme.pk)},
            ),
            data=json.dumps(str(ACTIVE_RESOURCE_INSTANCE_LIFECYCLE_STATE_ID)),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, HTTPStatus.BAD_REQUEST)
        self.assertIn("Other-Scheme", response.json()["message"])
        self.assertEqual(
            ResourceInstance.objects.get(
                pk=self.scheme.pk
            ).resource_instance_lifecycle_state_id,
            state_before,
        )
        self.assertEqual(
            {
                concept.pk: concept.resource_instance_lifecycle_state_id
                for concept in ResourceInstance.objects.filter(
                    pk__in=concept_states_before
                )
            },
            concept_states_before,
        )
        self.assertFalse(
            ResourceIdentifier.objects.filter(resourceid=self.scheme).exists()
        )

    def test_a_save_waits_while_another_saves_the_same_identifier_in_any_case(self):
        lock_held = threading.Event()
        release_lock = threading.Event()

        def save_in_another_session():
            with transaction.atomic():
                lock_scheme_identifier("BRAND-NEW")
                lock_held.set()
                release_lock.wait()
            connection.close()

        other_save = threading.Thread(target=save_in_another_session)
        other_save.start()
        lock_held.wait()
        try:
            with self.assertRaises(OperationalError), transaction.atomic():
                with connection.cursor() as cursor:
                    cursor.execute("SET LOCAL lock_timeout = '100ms'")
                validated_scheme_identifier("brand-new", self.scheme.pk)
        finally:
            release_lock.set()
            other_save.join()


class DuplicateSchemeIdentifierTests(SchemeWithConceptsTestCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.other_scheme = ResourceInstance.objects.create(
            graph_id=SCHEMES_GRAPH_ID, name="Other Scheme"
        )
        cls.schemes_by_resource_id = sorted(
            [cls.scheme, cls.other_scheme], key=lambda scheme: str(scheme.pk)
        )
        for scheme, identifier in zip(
            reversed(cls.schemes_by_resource_id), ["shared", "Shared"]
        ):
            ResourceIdentifier.objects.create(
                resourceid=scheme,
                identifier=identifier,
                source=IDENTIFIER_SOURCE,
            )

    def test_existing_duplicate_resolves_to_the_lowest_resource_id(self):
        lowest_scheme, highest_scheme = self.schemes_by_resource_id
        ResourceIdentifier.objects.filter(resourceid=lowest_scheme).update(
            identifier="shared"
        )

        self.assertEqual(resolve_scheme_identifier("shared"), lowest_scheme.pk)

    def test_duplicates_are_listed_ignoring_case(self):
        output = StringIO()

        call_command("list_duplicate_scheme_identifiers", stdout=output)

        self.assertIn(str(self.scheme.pk), output.getvalue())
        self.assertIn(str(self.other_scheme.pk), output.getvalue())
