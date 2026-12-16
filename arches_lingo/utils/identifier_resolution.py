import re

from django.db import connection
from django.utils.translation import gettext as _

from arches.app.models.models import ResourceIdentifier, ResourceInstance, TileModel

from arches_lingo.const import (
    CONCEPTS_GRAPH_ID,
    CONCEPTS_PART_OF_SCHEME_NODEGROUP_ID,
    SCHEMES_GRAPH_ID,
    IDENTIFIER_SOURCE,
    URI_CONTENT_NODE,
    URI_NODEGROUP,
)
from arches_lingo.permissions import is_lingo_editor
from arches_lingo.utils.concept_lifecycle import DRAFT_STATE_ID

SCHEME_IDENTIFIER_PATTERN = re.compile(r"^[-a-zA-Z0-9_]+$")  # matches Django's <slug:>

# Hashed into the first key of a two-key advisory lock. Two-key locks never
# share a key with single-key ones (such as the tile trigger lock); this first
# key keeps the identifier locks apart from other two-key locks.
SCHEME_IDENTIFIER_LOCK_NAMESPACE = "arches_lingo.scheme_identifier"


class SchemeIdentifierError(ValueError):
    pass


class SchemeIdentifierConflict(SchemeIdentifierError):
    pass


def resolve_scheme_identifier(scheme_identifier):
    return (
        ResourceIdentifier.objects.filter(
            identifier=scheme_identifier,
            source=IDENTIFIER_SOURCE,
            resourceid__graph_id=SCHEMES_GRAPH_ID,
        )
        .order_by("resourceid_id")
        .values_list("resourceid", flat=True)
        .first()
    )


def validated_scheme_identifier(raw_identifier, scheme_resource_instance_id):
    """Returns the trimmed identifier, or raises SchemeIdentifierError. Scheme
    identifiers are resolved among all schemes, so one that another scheme
    already has, ignoring case, would make the scheme's URL ambiguous.

    ResourceIdentifier has no unique constraint, so call this inside the
    transaction that saves the identifier: it locks the identifier until that
    transaction ends, and a concurrent save of the same identifier waits."""
    scheme_identifier = (raw_identifier or "").strip()
    if not scheme_identifier:
        raise SchemeIdentifierError(_("An identifier is required."))
    if not SCHEME_IDENTIFIER_PATTERN.fullmatch(scheme_identifier):
        raise SchemeIdentifierError(
            _("Use only letters, numbers, hyphens and underscores.")
        )
    lock_scheme_identifier(scheme_identifier)
    if (
        ResourceIdentifier.objects.filter(
            identifier__iexact=scheme_identifier,
            source=IDENTIFIER_SOURCE,
            resourceid__graph_id=SCHEMES_GRAPH_ID,
        )
        .exclude(resourceid_id=scheme_resource_instance_id)
        .exists()
    ):
        raise SchemeIdentifierConflict(
            _(
                "Another scheme already uses the identifier %(identifier)s. "
                "Please choose a different identifier."
            )
            % {"identifier": scheme_identifier}
        )
    return scheme_identifier


def lock_scheme_identifier(scheme_identifier):
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT pg_advisory_xact_lock(hashtext(%s), hashtext(lower(%s)))",
            [SCHEME_IDENTIFIER_LOCK_NAMESPACE, scheme_identifier],
        )


def resolve_concept_identifier(scheme_identifier, concept_identifier):
    """Concept identifiers are numbered per scheme, so the same identifier
    exists in every scheme; only a concept in the named scheme matches."""
    scheme_resource_instance_id = resolve_scheme_identifier(scheme_identifier)
    if scheme_resource_instance_id is None:
        return None

    concepts_in_scheme = TileModel.objects.filter(
        nodegroup_id=CONCEPTS_PART_OF_SCHEME_NODEGROUP_ID,
        **{
            f"data__{CONCEPTS_PART_OF_SCHEME_NODEGROUP_ID}__contains": [
                {"resourceId": str(scheme_resource_instance_id)}
            ]
        },
    ).values("resourceinstance_id")

    return (
        ResourceIdentifier.objects.filter(
            identifier=concept_identifier,
            source=IDENTIFIER_SOURCE,
            resourceid__graph_id=CONCEPTS_GRAPH_ID,
            resourceid__in=concepts_in_scheme,
        )
        .values_list("resourceid", flat=True)
        .first()
    )


def resolve_identifier_route(scheme_identifier, concept_identifier=None):
    if concept_identifier:
        return resolve_concept_identifier(scheme_identifier, concept_identifier)
    return resolve_scheme_identifier(scheme_identifier)


def resolve_concept_uri(uri):
    return (
        TileModel.objects.filter(
            nodegroup_id=URI_NODEGROUP,
            **{f"data__{URI_CONTENT_NODE}": uri},
        )
        .values_list("resourceinstance_id", flat=True)
        .first()
    )


def is_resolvable_for_user(resource_id, user):
    """Drafts are resolved only for users who can edit them."""
    if is_lingo_editor(user):
        return True
    return not ResourceInstance.objects.filter(
        pk=resource_id, resource_instance_lifecycle_state_id=DRAFT_STATE_ID
    ).exists()
