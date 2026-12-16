import uuid

from django.db import connection
from django.db.models import Q

from arches.app.models.models import EditLog, ResourceInstance, TileModel
from arches.app.models.tile import Tile

from arches_lingo.const import (
    CLASSIFICATION_STATUS_ASCRIBED_CLASSIFICATION_NODEID,
    CLASSIFICATION_STATUS_NODEGROUP,
    CONCEPTS_PART_OF_SCHEME_NODEGROUP_ID,
    TOP_CONCEPT_OF_NODE_AND_NODEGROUP,
)
from arches_lingo.utils.resource_edit_log import (
    record_deletions,
    record_lifecycle_state_changes,
)
from arches_lingo.utils.search_index_sync import update_search_index

DRAFT_STATE_ID = uuid.UUID("0e7f8c6d-1f7b-4c2a-9a0c-2b9e0d6c8f11")
EDITING_STATE_ID = uuid.UUID("b3a6a0d2-2b5c-4c2f-9d6c-0c2a5b7d1e8f")
PUBLISHED_STATE_ID = uuid.UUID("6b0f1a7b-5b3d-4b2a-8a5b-7c3a1b0f2d9e")
RETIRED_STATE_ID = uuid.UUID("9d2e1c0b-7a6b-4b3d-8c1a-0f2d9e6b0a7c")
LOCKED_STATE_ID = uuid.UUID("c9f7e3d1-2a5b-4c8d-9e6f-3b0a1d2e4f7c")

# Lifecycle states an imported vocabulary can be placed in, by the name a user
# would type. Locked and Retired both disallow editing; Locked is the state for
# a vocabulary mirrored from an external authority.
LIFECYCLE_STATE_IDS_BY_NAME = {
    "draft": DRAFT_STATE_ID,
    "published": PUBLISHED_STATE_ID,
    "editing": EDITING_STATE_ID,
    "retired": RETIRED_STATE_ID,
    "locked": LOCKED_STATE_ID,
}

# Lifecycle states whose URIs we treat as publicly resolvable to anonymous consumers.
# Retired resources stay resolvable (marked owl:deprecated in the serialized output) so
# that previously published URIs do not break. These states do not strictly guarantee
# prior publication: a resource can be retired or locked directly from draft, in which
# case it is anonymously resolvable here as well.
PUBLICLY_DEREFERENCEABLE_STATE_IDS = frozenset(
    {PUBLISHED_STATE_ID, LOCKED_STATE_ID, RETIRED_STATE_ID}
)

STRATEGY_REPARENT = "reparent"
STRATEGY_DELETE_CHILDREN = "delete_children"
STRATEGY_ORPHAN = "orphan"
# Only reachable from a merge: children move to the surviving concept rather than
# up to the retiring concept's own parents, which is what an editor expects when
# one concept has just been folded into another.
STRATEGY_REPARENT_TO_SURVIVOR = "reparent_to_survivor"

VALID_STRATEGIES = {STRATEGY_REPARENT, STRATEGY_DELETE_CHILDREN, STRATEGY_ORPHAN}


CANNOT_RECEIVE_NOT_EDITABLE = "not_editable"
CANNOT_RECEIVE_SCHEME_LOCKED = "scheme_locked"


def reasons_concepts_cannot_receive_data(
    concept_ids, scheme_ids_by_concept_id, user_is_lingo_admin
):
    """Return ``{concept_id: reason}`` for concepts that may not take new tiles.

    Absent means writable. The concept matching "link" action, the reconciliation
    worksheet's ``editable`` column and the match-link import all apply this rule.
    Locking a scheme moves its concepts into Locked; a lingo admin may still edit
    them, and an editor is told the scheme is locked rather than that the concept
    is not editable.
    """
    lifecycle_by_concept_id = {
        str(concept_id): (lifecycle_state_id, can_edit)
        for concept_id, lifecycle_state_id, can_edit in ResourceInstance.objects.filter(
            pk__in=concept_ids
        ).values_list(
            "pk",
            "resource_instance_lifecycle_state_id",
            "resource_instance_lifecycle_state__can_edit_resource_instances",
        )
    }
    reasons = {}
    locked_concept_ids = set()
    for concept_id in concept_ids:
        lifecycle_state_id, can_edit = lifecycle_by_concept_id.get(
            concept_id, (None, False)
        )
        if lifecycle_state_id == LOCKED_STATE_ID:
            locked_concept_ids.add(concept_id)
            if user_is_lingo_admin:
                continue
        if not can_edit:
            reasons[concept_id] = CANNOT_RECEIVE_NOT_EDITABLE
    if user_is_lingo_admin:
        return reasons

    locked_scheme_ids = {
        str(scheme_id)
        for scheme_id in ResourceInstance.objects.filter(
            pk__in={
                scheme_id
                for scheme_id in scheme_ids_by_concept_id.values()
                if scheme_id
            },
            resource_instance_lifecycle_state_id=LOCKED_STATE_ID,
        ).values_list("pk", flat=True)
    }
    for concept_id in concept_ids:
        is_in_locked_scheme = (
            scheme_ids_by_concept_id.get(concept_id) in locked_scheme_ids
        )
        if is_in_locked_scheme and (
            concept_id not in reasons or concept_id in locked_concept_ids
        ):
            reasons[concept_id] = CANNOT_RECEIVE_SCHEME_LOCKED
    return reasons


def get_narrower_ids(concept_id: str) -> set[str]:
    return {
        str(pk)
        for pk in TileModel.objects.filter(
            nodegroup_id=CLASSIFICATION_STATUS_NODEGROUP,
            **{
                f"data__{CLASSIFICATION_STATUS_ASCRIBED_CLASSIFICATION_NODEID}__contains": [
                    {"resourceId": concept_id}
                ]
            },
        ).values_list("resourceinstance_id", flat=True)
    }


def get_broader_ids(concept_id: str) -> set[str]:
    broader_concept_ids = set()

    for classification_status_tile in TileModel.objects.filter(
        nodegroup_id=CLASSIFICATION_STATUS_NODEGROUP,
        resourceinstance_id=concept_id,
    ):
        resource_references = (
            classification_status_tile.data.get(
                CLASSIFICATION_STATUS_ASCRIBED_CLASSIFICATION_NODEID
            )
            or []
        )

        for resource_reference in resource_references:
            if resource_reference.get("resourceId"):
                broader_concept_ids.add(resource_reference["resourceId"])

    return broader_concept_ids


def get_broader_ids_by_concept_id(concept_ids) -> dict[str, set[str]]:
    broader_ids_by_concept_id = {}
    for concept_id, resource_references in TileModel.objects.filter(
        nodegroup_id=CLASSIFICATION_STATUS_NODEGROUP,
        resourceinstance_id__in=concept_ids,
    ).values_list(
        "resourceinstance_id",
        f"data__{CLASSIFICATION_STATUS_ASCRIBED_CLASSIFICATION_NODEID}",
    ):
        broader_ids_by_concept_id.setdefault(str(concept_id), set()).update(
            resource_reference["resourceId"]
            for resource_reference in resource_references or []
            if resource_reference.get("resourceId")
        )
    return broader_ids_by_concept_id


def get_scheme_id_if_top_concept(concept_id: str) -> str | None:
    top_concept_of_tile = TileModel.objects.filter(
        nodegroup_id=TOP_CONCEPT_OF_NODE_AND_NODEGROUP,
        resourceinstance_id=concept_id,
    ).first()

    if not top_concept_of_tile:
        return None

    resource_references = (
        top_concept_of_tile.data.get(TOP_CONCEPT_OF_NODE_AND_NODEGROUP) or []
    )
    return resource_references[0]["resourceId"] if resource_references else None


def get_all_descendant_ids(concept_id: str) -> set[str]:
    """Walk the whole subtree in one query. Each level is found through the
    broader-concept GIN index from migration 0013, and UNION drops concepts
    already reached, so a cycle in the hierarchy ends the walk."""
    descendant_query = f"""
        WITH RECURSIVE descendants(concept_id) AS (
            SELECT %(concept_id)s::uuid
          UNION
            SELECT narrower_tiles.resourceinstanceid
            FROM descendants
            JOIN tiles AS narrower_tiles
              ON narrower_tiles.nodegroupid = '{CLASSIFICATION_STATUS_NODEGROUP}'::uuid
             AND narrower_tiles.tiledata -> '{CLASSIFICATION_STATUS_ASCRIBED_CLASSIFICATION_NODEID}'
                 @> jsonb_build_array(
                     jsonb_build_object('resourceId', descendants.concept_id::text)
                 )
        )
        SELECT concept_id FROM descendants WHERE concept_id <> %(concept_id)s::uuid
    """
    with connection.cursor() as cursor:
        cursor.execute(descendant_query, {"concept_id": str(concept_id)})
        return {str(row[0]) for row in cursor.fetchall()}


def get_descendant_ids_to_retire(concept_id: str) -> set[str]:
    """Descendants left without a non-retired parent once concept_id retires.

    In a polyhierarchy a descendant can also sit under a concept outside the
    retiring subtree; that descendant, and everything it keeps active beneath
    it, stays as it is.
    """
    descendant_ids = get_all_descendant_ids(concept_id)
    broader_ids_by_concept_id = get_broader_ids_by_concept_id(descendant_ids)
    retired_ids = {
        str(retired_id)
        for retired_id in ResourceInstance.objects.filter(
            pk__in=set().union(*broader_ids_by_concept_id.values()),
            resource_instance_lifecycle_state_id=RETIRED_STATE_ID,
        ).values_list("pk", flat=True)
    }

    retiring_ids = set(descendant_ids)
    while True:
        inactive_ids = retiring_ids | retired_ids | {concept_id}
        kept_ids = {
            descendant_id
            for descendant_id in retiring_ids
            if broader_ids_by_concept_id.get(descendant_id, set()) - inactive_ids
        }
        if not kept_ids:
            return retiring_ids
        retiring_ids -= kept_ids


def reparent_children(
    concept_id: str,
    parent_ids: set[str],
    scheme_id: str | None,
    edit_transaction_id=None,
):
    """Move children of concept_id up to its parents.

    If the concept being removed was itself a top concept, children with no
    remaining broader parent are promoted to top concepts of the same scheme.

    Tiles are saved unindexed; the caller indexes everything the transaction
    touched in one pass. See `index_concepts_in_transaction`.
    """
    child_classification_tiles = TileModel.objects.filter(
        nodegroup_id=CLASSIFICATION_STATUS_NODEGROUP,
        **{
            f"data__{CLASSIFICATION_STATUS_ASCRIBED_CLASSIFICATION_NODEID}__contains": [
                {"resourceId": concept_id}
            ]
        },
    )
    for classification_tile in child_classification_tiles:
        existing_broader_references = (
            classification_tile.data.get(
                CLASSIFICATION_STATUS_ASCRIBED_CLASSIFICATION_NODEID
            )
            or []
        )
        updated_broader_references = [
            resource_reference
            for resource_reference in existing_broader_references
            if resource_reference.get("resourceId") != concept_id
        ]

        already_referenced_parent_ids = {
            resource_reference.get("resourceId")
            for resource_reference in updated_broader_references
        }
        for parent_id in parent_ids:
            if parent_id not in already_referenced_parent_ids:
                updated_broader_references.append({"resourceId": parent_id})

        if updated_broader_references:
            tile = Tile.objects.get(tileid=classification_tile.tileid)
            tile.data = {
                **tile.data,
                CLASSIFICATION_STATUS_ASCRIBED_CLASSIFICATION_NODEID: updated_broader_references,
            }
            tile.save(request=None, transaction_id=edit_transaction_id, index=False)
        else:
            classification_tile.delete()

            if scheme_id:
                Tile(
                    resourceinstance_id=classification_tile.resourceinstance_id,
                    nodegroup_id=TOP_CONCEPT_OF_NODE_AND_NODEGROUP,
                    data={
                        TOP_CONCEPT_OF_NODE_AND_NODEGROUP: [{"resourceId": scheme_id}]
                    },
                ).save(
                    request=None,
                    transaction_id=edit_transaction_id,
                    index=False,
                )


def orphan_children(concept_id: str, edit_transaction_id=None):
    """Remove concept_id as a broader parent from all its children.

    Tiles are saved unindexed; the caller indexes everything the transaction
    touched in one pass. See `index_concepts_in_transaction`.
    """
    child_classification_tiles = TileModel.objects.filter(
        nodegroup_id=CLASSIFICATION_STATUS_NODEGROUP,
        **{
            f"data__{CLASSIFICATION_STATUS_ASCRIBED_CLASSIFICATION_NODEID}__contains": [
                {"resourceId": concept_id}
            ]
        },
    )

    for classification_tile in child_classification_tiles:
        existing_broader_references = (
            classification_tile.data.get(
                CLASSIFICATION_STATUS_ASCRIBED_CLASSIFICATION_NODEID
            )
            or []
        )

        updated_broader_references = [
            resource_reference
            for resource_reference in existing_broader_references
            if resource_reference.get("resourceId") != concept_id
        ]

        if updated_broader_references:
            tile = Tile.objects.get(tileid=classification_tile.tileid)
            tile.data = {
                **tile.data,
                CLASSIFICATION_STATUS_ASCRIBED_CLASSIFICATION_NODEID: updated_broader_references,
            }
            tile.save(request=None, transaction_id=edit_transaction_id, index=False)
        else:
            classification_tile.delete()


def has_non_draft_descendants(concept_id: str) -> bool:
    return any_not_in_draft(get_all_descendant_ids(concept_id))


def any_not_in_draft(concept_ids) -> bool:
    return (
        ResourceInstance.objects.filter(pk__in=concept_ids)
        .exclude(resource_instance_lifecycle_state_id=DRAFT_STATE_ID)
        .exists()
    )


def delete_concept(
    concept: ResourceInstance,
    strategy: str | None,
    reparent_target_id: str | None = None,
    edit_transaction_id=None,
    user=None,
):
    """Delete a concept, rehoming its children according to `strategy`.

    Each deletion is recorded in the edit log under `edit_transaction_id`.
    Like `retire_concept`, this writes nothing to the search index; the caller
    runs `index_concepts_in_transaction(edit_transaction_id)` once afterwards,
    which also removes the deleted concepts from it.
    """
    concept_id = str(concept.pk)

    if strategy == STRATEGY_REPARENT_TO_SURVIVOR and reparent_target_id:
        reparent_children(
            concept_id,
            {str(reparent_target_id)},
            get_scheme_id_if_top_concept(concept_id),
            edit_transaction_id,
        )

    elif strategy == STRATEGY_DELETE_CHILDREN:
        descendant_ids = get_all_descendant_ids(concept_id)
        if any_not_in_draft(descendant_ids):
            raise ValueError(
                "One or more descendant concepts have been published and cannot be deleted."
            )
        record_deletions(descendant_ids, user, edit_transaction_id)
        ResourceInstance.objects.filter(pk__in=descendant_ids).delete()

    elif strategy == STRATEGY_REPARENT:
        reparent_children(
            concept_id,
            get_broader_ids(concept_id),
            get_scheme_id_if_top_concept(concept_id),
            edit_transaction_id,
        )

    elif strategy == STRATEGY_ORPHAN:
        orphan_children(concept_id, edit_transaction_id)

    record_deletions([concept_id], user, edit_transaction_id)
    concept.delete()


def retire_concept(
    concept: ResourceInstance,
    strategy: str | None,
    reparent_target_id: str | None = None,
    edit_transaction_id=None,
    user=None,
):
    """Retire a concept, rehoming its children according to `strategy`.

    Nothing here writes to the search index: rehoming touches one tile per
    child, and indexing inside that loop costs a round trip per child. The
    caller runs `index_concepts_in_transaction(edit_transaction_id)` once
    afterwards instead, which is why a merge can hand in its own transaction id
    and have the whole operation indexed in a single pass.
    """
    concept_id = str(concept.pk)

    if strategy == STRATEGY_REPARENT_TO_SURVIVOR and reparent_target_id:
        reparent_children(
            concept_id,
            {str(reparent_target_id)},
            get_scheme_id_if_top_concept(concept_id),
            edit_transaction_id,
        )

    elif strategy == STRATEGY_DELETE_CHILDREN:
        set_lifecycle_state(
            get_descendant_ids_to_retire(concept_id),
            RETIRED_STATE_ID,
            user,
            edit_transaction_id,
        )

    elif strategy == STRATEGY_REPARENT:
        reparent_children(
            concept_id,
            get_broader_ids(concept_id),
            get_scheme_id_if_top_concept(concept_id),
            edit_transaction_id,
        )

    elif strategy == STRATEGY_ORPHAN:
        orphan_children(concept_id, edit_transaction_id)

    change_concept_lifecycle_state(concept, RETIRED_STATE_ID, user, edit_transaction_id)


def index_concepts_in_transaction(edit_transaction_id, additional_concept_ids=()):
    """Index every resource an edit transaction touched, in one bulk pass.

    Tile.save() indexes a whole resource per call, so an operation that writes
    many tiles pays a round trip per tile. Deferring to a single bulk index at
    the end costs one pass over the resources actually affected, and skips the
    intermediate states nobody ever searches for.

    `additional_concept_ids` covers resources changed without an edit-log row.
    Resources that no longer exist are removed from the index instead. A large
    pass is handed to a celery worker.
    """
    resource_ids = set(str(concept_id) for concept_id in additional_concept_ids)
    if edit_transaction_id:
        resource_ids.update(
            str(resource_id)
            for resource_id in EditLog.objects.filter(transactionid=edit_transaction_id)
            .values_list("resourceinstanceid", flat=True)
            .distinct()
            if resource_id
        )

    if not resource_ids:
        return

    existing_resource_ids = {
        str(resource_id)
        for resource_id in ResourceInstance.objects.filter(
            pk__in=resource_ids
        ).values_list("pk", flat=True)
    }
    update_search_index(
        changed_resource_ids=existing_resource_ids,
        deleted_resource_ids=resource_ids - existing_resource_ids,
    )


def set_lifecycle_state(concept_ids, new_state_id, user, edit_transaction_id):
    """Set the lifecycle state of many concepts with one update, recording
    each change in the edit log so `index_concepts_in_transaction` finds it."""
    record_lifecycle_state_changes(concept_ids, new_state_id, user, edit_transaction_id)
    ResourceInstance.objects.filter(pk__in=concept_ids).exclude(
        resource_instance_lifecycle_state_id=new_state_id
    ).update(resource_instance_lifecycle_state_id=new_state_id)


def change_concept_lifecycle_state(
    concept: ResourceInstance, new_state_id, user, edit_transaction_id
):
    record_lifecycle_state_changes(
        [concept.pk], new_state_id, user, edit_transaction_id
    )
    concept.resource_instance_lifecycle_state_id = new_state_id
    concept.save(update_fields=["resource_instance_lifecycle_state"])


def unretire_concept(
    concept: ResourceInstance, cascade: bool, user=None, edit_transaction_id=None
):
    if cascade:
        set_lifecycle_state(
            ResourceInstance.objects.filter(
                pk__in=get_all_descendant_ids(str(concept.pk)),
                resource_instance_lifecycle_state_id=RETIRED_STATE_ID,
            ).values("pk"),
            EDITING_STATE_ID,
            user,
            edit_transaction_id,
        )
    change_concept_lifecycle_state(concept, EDITING_STATE_ID, user, edit_transaction_id)


def get_retired_concepts_in_scheme(scheme_id):
    scheme_id = str(scheme_id)
    concepts_in_scheme = (
        TileModel.objects.filter(
            Q(
                nodegroup_id=CONCEPTS_PART_OF_SCHEME_NODEGROUP_ID,
                **{
                    f"data__{CONCEPTS_PART_OF_SCHEME_NODEGROUP_ID}__contains": [
                        {"resourceId": scheme_id}
                    ]
                },
            )
            | Q(
                nodegroup_id=TOP_CONCEPT_OF_NODE_AND_NODEGROUP,
                **{
                    f"data__{TOP_CONCEPT_OF_NODE_AND_NODEGROUP}__contains": [
                        {"resourceId": scheme_id}
                    ]
                },
            )
        )
        .values("resourceinstance_id")
        .distinct()
    )
    return ResourceInstance.objects.filter(
        pk__in=concepts_in_scheme,
        resource_instance_lifecycle_state_id=RETIRED_STATE_ID,
    )


def unretire_concepts_in_scheme(scheme_id, user, edit_transaction_id):
    set_lifecycle_state(
        get_retired_concepts_in_scheme(scheme_id).values("pk"),
        EDITING_STATE_ID,
        user,
        edit_transaction_id,
    )
