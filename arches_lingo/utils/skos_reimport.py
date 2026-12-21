import logging
from collections import defaultdict
from dataclasses import dataclass, field
from itertools import batched

from django.db import connection, transaction
from django.db.models import F, Q
from django.utils import timezone
from django.utils.translation import gettext as _

from arches.app.etl_modules.save import (
    _post_save_edit_log,
    _update_load_details,
    log_event_details,
)
from arches.app.etl_modules.staging_to_tile import staging_to_tile
from arches.app.models.models import (
    EditLog,
    LoadEvent,
    LoadStaging,
    Node,
    ResourceInstance,
    TileModel,
)
from arches.app.models.system_settings import settings

from arches_lingo.const import (
    CONCEPTS_GRAPH_ID,
    SCHEME_URI_CONTENT_NODE,
    SCHEME_URI_NODEGROUP,
    SCHEMES_GRAPH_ID,
    URI_CONTENT_NODE,
    URI_NODEGROUP,
)
from arches_lingo.utils.concept_lifecycle import RETIRED_STATE_ID
from arches_lingo.utils.tile_triggers import tile_triggers_disabled

logger = logging.getLogger(__name__)

OVERWRITE = "overwrite"
IGNORE = "ignore"

# Accepts the spellings other `packages -ow` operations take, so a yes/no answer
# is not silently read as Overwrite. An empty value keeps the Overwrite default
# of `packages -o import_reference_data`.
OVERWRITE_OPTION_ALIASES = {
    "": OVERWRITE,
    "overwrite": OVERWRITE,
    "t": OVERWRITE,
    "true": OVERWRITE,
    "y": OVERWRITE,
    "yes": OVERWRITE,
    "ignore": IGNORE,
    "f": IGNORE,
    "false": IGNORE,
    "n": IGNORE,
    "no": IGNORE,
}

LINGO_GRAPH_IDS = [SCHEMES_GRAPH_ID, CONCEPTS_GRAPH_ID]

# The nodegroups a SKOS file fully describes, so an overwrite replaces them.
# The rest (concept type, URIs, identifiers, images, sources) are only filled
# in where empty: SKOS cannot carry them, or the import writes a placeholder
# (every concept arrives typed "concept") that would undo an editor's choice.
SKOS_SOURCED_NODEGROUP_ALIASES = frozenset(
    {
        "appellative_status",
        "statement",
        "match_status",
        "classification_status",
        "relation_status",
        "part_of_scheme",
        "top_concept_of",
    }
)

# A concept's type is replaced only when the file states one in dcterms:type.
CONCEPT_TYPE_NODEGROUP_ALIAS = "type"

# The nodes an import sets on each tile it replaces. An existing tile holding
# the same values is kept instead, together with what SKOS cannot carry: the
# sources, contributors and dates recorded on it, and its child tiles.
IMPORTED_NODE_ALIASES_BY_NODEGROUP_ALIAS = {
    "appellative_status": (
        "appellative_status_ascribed_name_content",
        "appellative_status_ascribed_name_language",
        "appellative_status_ascribed_relation",
    ),
    "statement": ("statement_content", "statement_type", "statement_language"),
    "match_status": (
        "match_status_ascribed_comparate",
        "match_status_ascribed_relation",
    ),
    "classification_status": ("classification_status_ascribed_classification",),
    "relation_status": (
        "relation_status_ascribed_comparate",
        "relation_status_ascribed_relation",
    ),
    "part_of_scheme": ("part_of_scheme",),
    "top_concept_of": ("top_concept_of",),
    CONCEPT_TYPE_NODEGROUP_ALIAS: (CONCEPT_TYPE_NODEGROUP_ALIAS,),
}
RESOURCE_INSTANCE_DATATYPES = frozenset({"resource-instance", "resource-instance-list"})
REFERENCE_DATATYPE = "reference"

UNEDITABLE_RESOURCES_SHOWN_IN_ERROR = 10
SUBJECT_URI_LOOKUP_BATCH_SIZE = 5000
RESOURCE_BATCH_SIZE = 5000


class ReimportBlockedError(Exception):
    pass


@dataclass
class TileReplacementPlan:
    """What an Overwrite re-import replaces on resources that already exist.

    Every SKOS-sourced tile of `replaced_resource_ids` is replaced, and the
    type tile of `retyped_resource_ids`, except the `kept_tile_ids`: existing
    tiles an incoming tile repeats. `retired_concept_ids` are left as they are.
    """

    replaced_resource_ids: set = field(default_factory=set)
    retired_concept_ids: set = field(default_factory=set)
    retyped_resource_ids: set = field(default_factory=set)
    kept_tile_ids: set = field(default_factory=set)


def normalize_overwrite_option(overwrite_option):
    normalized_option = OVERWRITE_OPTION_ALIASES.get(
        str(overwrite_option or "").strip().lower()
    )
    if normalized_option is None:
        raise ValueError(
            _(
                'Unknown overwrite option "{option}". Use "{overwrite}" or "{ignore}".'
            ).format(option=overwrite_option, overwrite=OVERWRITE, ignore=IGNORE)
        )
    return normalized_option


def find_resource_ids_by_subject_uri(
    subject_uris, same_as_resource_ids_by_subject_uri=None
):
    """Map subject URIs to the existing schemes and concepts they describe.

    A subject matches, in order: the resource its owl:sameAs names, as Lingo's
    own export writes for a published resource, the resource an earlier import
    loaded from it (its legacy id), then a resource whose minted URI it is.
    owl:sameAs comes first because it names the resource the file was exported
    from, while a legacy id can belong to a copy an earlier import made.
    Batched because a full vocabulary such as AAT has far too many subjects
    for a single IN clause.
    """
    subject_uris = set(subject_uris)
    resource_ids_by_subject_uri = find_existing_same_as_resource_ids(
        {
            subject_uri: resource_id
            for subject_uri, resource_id in (
                same_as_resource_ids_by_subject_uri or {}
            ).items()
            if subject_uri in subject_uris
        }
    )
    resource_ids_by_subject_uri.update(
        find_resource_ids_by_legacyid(
            subject_uri
            for subject_uri in subject_uris
            if subject_uri not in resource_ids_by_subject_uri
        )
    )
    resource_ids_by_subject_uri.update(
        find_resource_ids_by_minted_uri(
            subject_uri
            for subject_uri in subject_uris
            if subject_uri not in resource_ids_by_subject_uri
        )
    )
    return resource_ids_by_subject_uri


def find_resource_ids_by_legacyid(subject_uris):
    resource_ids_by_subject_uri = {}
    for subject_uri_batch in batched(subject_uris, SUBJECT_URI_LOOKUP_BATCH_SIZE):
        resource_ids_by_subject_uri.update(
            ResourceInstance.objects.filter(
                graph_id__in=LINGO_GRAPH_IDS, legacyid__in=subject_uri_batch
            ).values_list("legacyid", "resourceinstanceid")
        )
    return resource_ids_by_subject_uri


def find_existing_same_as_resource_ids(same_as_resource_ids_by_subject_uri):
    """Keep the owl:sameAs targets that are schemes or concepts in this Lingo."""
    existing_resource_ids = set()
    for resource_id_batch in batched(
        set(same_as_resource_ids_by_subject_uri.values()),
        SUBJECT_URI_LOOKUP_BATCH_SIZE,
    ):
        existing_resource_ids.update(
            ResourceInstance.objects.filter(
                graph_id__in=LINGO_GRAPH_IDS, resourceinstanceid__in=resource_id_batch
            ).values_list("resourceinstanceid", flat=True)
        )
    return {
        subject_uri: resource_id
        for subject_uri, resource_id in same_as_resource_ids_by_subject_uri.items()
        if resource_id in existing_resource_ids
    }


def find_resource_ids_by_minted_uri(subject_uris):
    resource_ids_by_subject_uri = {}
    for subject_uri_batch in batched(subject_uris, SUBJECT_URI_LOOKUP_BATCH_SIZE):
        for uri_nodegroup_id, uri_content_node_id in (
            (URI_NODEGROUP, URI_CONTENT_NODE),
            (SCHEME_URI_NODEGROUP, SCHEME_URI_CONTENT_NODE),
        ):
            for subject_uri, resource_id in TileModel.objects.filter(
                nodegroup_id=uri_nodegroup_id,
                **{f"data__{uri_content_node_id}__in": subject_uri_batch},
            ).values_list(f"data__{uri_content_node_id}", "resourceinstance_id"):
                resource_ids_by_subject_uri.setdefault(subject_uri, resource_id)
    return resource_ids_by_subject_uri


def prepare_resources_for_reimport(resources, overwrite_option):
    """Return the resources to load and what Overwrite replaces on existing ones.

    Ignore drops every resource that already exists. Overwrite keeps them but
    leaves retired concepts as they are, refuses other resources whose
    lifecycle state does not allow editing, and drops
    incoming tiles outside the SKOS-sourced nodegroups wherever the resource
    already has a tile in that nodegroup. A concept type the file states
    (`has_stated_type`) replaces the existing one.
    """
    replacement_plan = TileReplacementPlan()
    graph_id_by_existing_resource_id = dict(
        ResourceInstance.objects.filter(
            graph_id__in=LINGO_GRAPH_IDS,
            resourceinstanceid__in=[
                resource["resourceinstanceid"] for resource in resources
            ],
        ).values_list("resourceinstanceid", "graph_id")
    )
    if not graph_id_by_existing_resource_id:
        return resources, replacement_plan
    raise_if_any_resource_is_the_other_kind(resources, graph_id_by_existing_resource_id)
    existing_resource_ids = set(graph_id_by_existing_resource_id)

    if normalize_overwrite_option(overwrite_option) == IGNORE:
        resources_to_load = [
            resource
            for resource in resources
            if resource["resourceinstanceid"] not in existing_resource_ids
        ]
        return resources_to_load, replacement_plan

    # Lingo's export includes retired concepts, so one would otherwise block
    # the re-import of any scheme that has one.
    replacement_plan.retired_concept_ids = set(
        ResourceInstance.objects.filter(
            pk__in=existing_resource_ids,
            graph_id=CONCEPTS_GRAPH_ID,
            resource_instance_lifecycle_state_id=RETIRED_STATE_ID,
        ).values_list("pk", flat=True)
    )
    existing_resource_ids -= replacement_plan.retired_concept_ids
    resources = [
        resource
        for resource in resources
        if resource["resourceinstanceid"] not in replacement_plan.retired_concept_ids
    ]
    raise_if_any_resource_is_uneditable(existing_resource_ids)

    replacement_plan.replaced_resource_ids = existing_resource_ids
    existing_nodegroup_aliases = find_nodegroup_aliases_with_tiles(
        existing_resource_ids
    )
    for resource in resources:
        resource_id = resource["resourceinstanceid"]
        if resource_id not in existing_resource_ids:
            continue
        replaced_nodegroup_aliases = SKOS_SOURCED_NODEGROUP_ALIASES
        if resource.get("has_stated_type"):
            replaced_nodegroup_aliases = SKOS_SOURCED_NODEGROUP_ALIASES | {
                CONCEPT_TYPE_NODEGROUP_ALIAS
            }
            replacement_plan.retyped_resource_ids.add(resource_id)
        resource["tile_data"] = [
            mock_tile
            for mock_tile in resource["tile_data"]
            if next(iter(mock_tile)) in replaced_nodegroup_aliases
            or next(iter(mock_tile)) not in existing_nodegroup_aliases[resource_id]
        ]
    return resources, replacement_plan


def fail_load_reusing_another_resources_legacy_ids(loadid):
    """Arches' check that staged legacy ids are new, made only for the
    resources the load creates: one it updates keeps the legacy id it has."""
    with connection.cursor() as cursor:
        cursor.execute(
            """
            UPDATE load_event SET error_message = %s, status = 'failed'
             WHERE loadid = %s::uuid
               AND EXISTS (
                   SELECT 1
                     FROM load_staging staged
                     JOIN resource_instances existing
                       ON existing.legacyid = staged.legacyid
                    WHERE staged.loadid = %s::uuid
                      AND NOT EXISTS (
                          SELECT 1
                            FROM resource_instances
                           WHERE resourceinstanceid = staged.resourceid
                      )
               )
            """,
            (
                _("Legacy id(s) already exist. Legacy ids must be unique"),
                loadid,
                loadid,
            ),
        )


def raise_if_any_resource_is_the_other_kind(
    resources, graph_id_by_existing_resource_id
):
    """Refuse a file that describes an existing concept as a scheme, or the
    reverse, as a concept's own export does with the concept at its root."""
    expected_graph_id_by_type = {
        "Scheme": str(SCHEMES_GRAPH_ID),
        "Concept": str(CONCEPTS_GRAPH_ID),
    }
    existing_graph_id_by_resource_id = {
        str(resource_id): str(graph_id)
        for resource_id, graph_id in graph_id_by_existing_resource_id.items()
    }
    mismatched_resources = [
        resource
        for resource in resources
        if existing_graph_id_by_resource_id.get(
            str(resource["resourceinstanceid"]),
            expected_graph_id_by_type[resource["type"]],
        )
        != expected_graph_id_by_type[resource["type"]]
    ]
    if not mismatched_resources:
        return
    shown_resources = ", ".join(
        str(resource.get("legacyid") or resource["resourceinstanceid"])
        for resource in mismatched_resources[:UNEDITABLE_RESOURCES_SHOWN_IN_ERROR]
    )
    raise ReimportBlockedError(
        _(
            "{count} subjects in the file are already in Lingo as the other kind "
            "of resource, such as a concept the file describes as a scheme, as a "
            "concept's own export does. Import the export of its scheme instead: "
            "{resources}"
        ).format(count=len(mismatched_resources), resources=shown_resources)
    )


def raise_if_any_resource_is_uneditable(resource_ids):
    uneditable_resources = list(
        ResourceInstance.objects.filter(
            resourceinstanceid__in=resource_ids,
            resource_instance_lifecycle_state__can_edit_resource_instances=False,
        ).values_list("legacyid", "resourceinstanceid")
    )
    if not uneditable_resources:
        return
    shown_resources = ", ".join(
        str(legacyid or resource_id)
        for legacyid, resource_id in uneditable_resources[
            :UNEDITABLE_RESOURCES_SHOWN_IN_ERROR
        ]
    )
    raise ReimportBlockedError(
        _(
            "{count} existing Schemes or Concepts cannot be overwritten because "
            "their lifecycle state does not allow editing: {resources}"
        ).format(count=len(uneditable_resources), resources=shown_resources)
    )


def find_nodegroup_aliases_with_tiles(resource_ids):
    alias_by_nodegroup_id = find_nodegroup_aliases_by_id()
    aliases_by_resource_id = defaultdict(set)
    for resource_id, nodegroup_id in (
        TileModel.objects.filter(resourceinstance_id__in=resource_ids)
        .values_list("resourceinstance_id", "nodegroup_id")
        .distinct()
    ):
        aliases_by_resource_id[resource_id].add(alias_by_nodegroup_id.get(nodegroup_id))
    return aliases_by_resource_id


def find_nodegroup_aliases_by_id():
    return dict(
        Node.objects.filter(
            graph_id__in=LINGO_GRAPH_IDS, nodeid=F("nodegroup_id")
        ).values_list("nodegroup_id", "alias")
    )


def find_imported_nodes_by_nodegroup_id():
    """Return {nodegroup id: [(node id, datatype)]} of the nodes an import sets."""
    imported_nodes_by_nodegroup_id = defaultdict(list)
    alias_by_nodegroup_id = find_nodegroup_aliases_by_id()
    for node_id, nodegroup_id, node_alias, datatype in Node.objects.filter(
        graph_id__in=LINGO_GRAPH_IDS,
        nodegroup_id__in=alias_by_nodegroup_id,
    ).values_list("nodeid", "nodegroup_id", "alias", "datatype"):
        nodegroup_alias = alias_by_nodegroup_id[nodegroup_id]
        if node_alias in IMPORTED_NODE_ALIASES_BY_NODEGROUP_ALIAS.get(
            nodegroup_alias, ()
        ):
            imported_nodes_by_nodegroup_id[str(nodegroup_id)].append(
                (str(node_id), datatype)
            )
    return imported_nodes_by_nodegroup_id


def comparable_node_value(datatype, value):
    """Reduce a tile value to what an import sets, ignoring generated parts
    such as a reference's labels or a relationship's cross-reference id."""
    if not value:
        return None
    if datatype in RESOURCE_INSTANCE_DATATYPES:
        return sorted(str(reference.get("resourceId")) for reference in value)
    if datatype == REFERENCE_DATATYPE:
        return sorted(str(reference.get("uri")) for reference in value)
    return value


def tiles_hold_same_imported_values(incoming_tiledata, existing_tiledata, nodes):
    """Compare the nodes the incoming tile sets. A node it leaves empty is one
    SKOS cannot carry, such as a relation type, so the existing value stands."""
    compared_nodes = [
        (node_id, datatype)
        for node_id, datatype in nodes
        if comparable_node_value(datatype, incoming_tiledata.get(node_id)) is not None
    ]
    return bool(compared_nodes) and all(
        comparable_node_value(datatype, incoming_tiledata.get(node_id))
        == comparable_node_value(datatype, existing_tiledata.get(node_id))
        for node_id, datatype in compared_nodes
    )


def keep_existing_tiles_matching(incoming_tiles, replacement_plan):
    """Keep each existing tile an incoming tile repeats, and return the ids of
    the incoming tiles that are therefore not written.

    `incoming_tiles` holds (incoming tile id, resource id, nodegroup id,
    tiledata) for one batch of replaced resources. Each existing tile is kept
    for at most one incoming tile.
    """
    imported_nodes_by_nodegroup_id = find_imported_nodes_by_nodegroup_id()
    existing_tiles_by_resource_and_nodegroup = defaultdict(list)
    for tile_id, resource_id, nodegroup_id, tiledata in TileModel.objects.filter(
        resourceinstance_id__in={incoming_tile[1] for incoming_tile in incoming_tiles},
        nodegroup_id__in=imported_nodes_by_nodegroup_id,
    ).values_list("tileid", "resourceinstance_id", "nodegroup_id", "data"):
        existing_tiles_by_resource_and_nodegroup[
            (str(resource_id), str(nodegroup_id))
        ].append((tile_id, tiledata or {}))

    repeated_incoming_tile_ids = set()
    for incoming_tile_id, resource_id, nodegroup_id, tiledata in incoming_tiles:
        candidate_tiles = existing_tiles_by_resource_and_nodegroup.get(
            (str(resource_id), str(nodegroup_id)), []
        )
        imported_nodes = imported_nodes_by_nodegroup_id[str(nodegroup_id)]
        for candidate_index, (existing_tile_id, existing_tiledata) in enumerate(
            candidate_tiles
        ):
            if tiles_hold_same_imported_values(
                tiledata, existing_tiledata, imported_nodes
            ):
                replacement_plan.kept_tile_ids.add(existing_tile_id)
                repeated_incoming_tile_ids.add(incoming_tile_id)
                del candidate_tiles[candidate_index]
                break
    return repeated_incoming_tile_ids


def keep_existing_tiles_matching_staged_tiles(loadid, replacement_plan):
    """Drop staged tiles that repeat an existing tile, keeping that tile."""
    for resource_id_batch in batched(
        replacement_plan.replaced_resource_ids, RESOURCE_BATCH_SIZE
    ):
        staged_tiles = [
            (
                staged_tile_id,
                resource_id,
                nodegroup_id,
                {
                    node_id: node_envelope.get("value")
                    for node_id, node_envelope in (staged_value or {}).items()
                },
            )
            for staged_tile_id, resource_id, nodegroup_id, staged_value in (
                LoadStaging.objects.filter(
                    load_event_id=loadid,
                    resourceid__in=resource_id_batch,
                    passes_validation=True,
                ).values_list("tileid", "resourceid", "nodegroup_id", "value")
            )
        ]
        repeated_staged_tile_ids = keep_existing_tiles_matching(
            staged_tiles, replacement_plan
        )
        for staged_tile_id_batch in batched(
            repeated_staged_tile_ids, SUBJECT_URI_LOOKUP_BATCH_SIZE
        ):
            LoadStaging.objects.filter(
                load_event_id=loadid, tileid__in=staged_tile_id_batch
            ).delete()


def delete_replaced_tiles(
    replacement_plan, resource_ids=None, edit_log_transaction_id=None
):
    """Remove the tiles an overwrite replaces, of `resource_ids` if given.

    With `edit_log_transaction_id`, each deleted tile gets a "tile delete" edit
    log entry under that transaction, alongside the "tile create" entries the
    staged save writes for their replacements. A load that bypasses staging
    writes no edit log, so it passes none.

    Deleting through the ORM also removes the resource relationships those
    tiles hold, which a raw delete would leave behind.
    """
    replaced_resource_ids = replacement_plan.replaced_resource_ids
    if resource_ids is not None:
        replaced_resource_ids = replaced_resource_ids & set(resource_ids)
    if not replaced_resource_ids:
        return
    skos_sourced_nodegroup_ids = []
    concept_type_nodegroup_ids = []
    for nodegroup_id, alias in find_nodegroup_aliases_by_id().items():
        if alias in SKOS_SOURCED_NODEGROUP_ALIASES:
            skos_sourced_nodegroup_ids.append(nodegroup_id)
        elif alias == CONCEPT_TYPE_NODEGROUP_ALIAS:
            concept_type_nodegroup_ids.append(nodegroup_id)

    for resource_id_batch in batched(replaced_resource_ids, RESOURCE_BATCH_SIZE):
        replaced_tiles = TileModel.objects.filter(
            Q(nodegroup_id__in=skos_sourced_nodegroup_ids)
            | Q(
                nodegroup_id__in=concept_type_nodegroup_ids,
                resourceinstance_id__in=replacement_plan.retyped_resource_ids
                & set(resource_id_batch),
            ),
            resourceinstance_id__in=resource_id_batch,
        )
        tile_ids_to_delete = (
            set(replaced_tiles.values_list("tileid", flat=True))
            - replacement_plan.kept_tile_ids
        )
        for tile_id_batch in batched(tile_ids_to_delete, RESOURCE_BATCH_SIZE):
            tiles_to_delete = TileModel.objects.filter(tileid__in=tile_id_batch)
            if edit_log_transaction_id:
                log_tile_deletions(tiles_to_delete, edit_log_transaction_id)
            tiles_to_delete.delete()


def log_tile_deletions(tiles_to_delete, transaction_id):
    """Write a "tile delete" edit log entry for each tile an overwrite removes.

    The child tiles the delete cascades to are logged too, and each entry keeps
    the tile's parent and sort order in `newvalue`, so undoing the load can put
    every tile back where it was. See utils.import_reversal.
    """
    deleted_at = timezone.now()
    tiles_and_their_children = TileModel.objects.filter(
        Q(pk__in=tiles_to_delete.values("pk"))
        | Q(parenttile__in=tiles_to_delete.values("pk"))
    )
    edit_log_entries = (
        EditLog(
            resourceclassid=str(graph_id),
            resourceinstanceid=str(resource_id),
            nodegroupid=str(nodegroup_id),
            tileinstanceid=str(tile_id),
            edittype="tile delete",
            oldvalue=tile_data,
            newvalue={
                "parenttile_id": str(parent_tile_id) if parent_tile_id else None,
                "sortorder": sortorder,
            },
            timestamp=deleted_at,
            note="replaced by SKOS import overwrite",
            transactionid=transaction_id,
        )
        for (
            tile_id,
            resource_id,
            graph_id,
            nodegroup_id,
            tile_data,
            parent_tile_id,
            sortorder,
        ) in tiles_and_their_children.values_list(
            "tileid",
            "resourceinstance_id",
            "resourceinstance__graph_id",
            "nodegroup_id",
            "data",
            "parenttile_id",
            "sortorder",
        ).iterator(
            chunk_size=settings.BULK_IMPORT_BATCH_SIZE
        )
    )
    for edit_log_batch in batched(edit_log_entries, settings.BULK_IMPORT_BATCH_SIZE):
        EditLog.objects.bulk_create(edit_log_batch)


def save_to_tiles_replacing_skos_sourced_tiles(
    userid, loadid, replacement_plan, index=True
):
    """Arches' save_to_tiles, deleting the tiles an overwrite replaces first.

    The deletes and the save share one transaction, so a failed save leaves
    the replaced tiles in place. save_to_tiles cannot provide that from inside
    an outer transaction: re-enabling the tile triggers issues its own COMMIT,
    which would commit the deletes even after staging_to_tile rolled back. The
    triggers are toggled outside that transaction instead, as save_to_tiles
    toggles them, so the lock it takes on `tiles` is not held for the save.
    """
    try:
        with tile_triggers_disabled(loadid):
            with transaction.atomic(), connection.cursor() as cursor:
                delete_replaced_tiles(replacement_plan, edit_log_transaction_id=loadid)
                log_event_details(cursor, loadid, "done|Saving the tiles...")
                staging_to_tile(loadid)
                _update_load_details(cursor, loadid)
    except Exception as error:
        logger.exception(error)
        LoadEvent.objects.filter(loadid=loadid).update(
            status="failed", load_end_time=timezone.now()
        )
        return {
            "status": 400,
            "success": False,
            "title": _("Failed to complete load"),
            "message": _("Unable to replace the existing tiles: {error}").format(
                error=error
            ),
        }
    return _post_save_edit_log(userid, loadid, index=index)
