import logging
from collections import defaultdict
from itertools import batched

from django.db import connection, transaction
from django.db.models import F, Q
from django.utils import timezone
from django.utils.translation import gettext as _

from arches.app.etl_modules.save import (
    _post_save_edit_log,
    _update_load_details,
    disable_tile_triggers,
    log_event_details,
)
from arches.app.etl_modules.staging_to_tile import staging_to_tile
from arches.app.models.models import (
    EditLog,
    LoadEvent,
    Node,
    ResourceInstance,
    TileModel,
)
from arches.app.models.system_settings import settings

from arches_lingo.const import CONCEPTS_GRAPH_ID, SCHEMES_GRAPH_ID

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

UNEDITABLE_RESOURCES_SHOWN_IN_ERROR = 10
SUBJECT_URI_LOOKUP_BATCH_SIZE = 5000


class ReimportBlockedError(Exception):
    pass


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


def find_resource_ids_by_subject_uri(subject_uris):
    """Map subject URIs to the resources an earlier import loaded from them.

    Batched because a full vocabulary such as AAT has far too many subjects
    for a single IN clause.
    """
    subject_uris = list(subject_uris)
    resource_ids_by_subject_uri = {}
    for batch_start in range(0, len(subject_uris), SUBJECT_URI_LOOKUP_BATCH_SIZE):
        resource_ids_by_subject_uri.update(
            ResourceInstance.objects.filter(
                graph_id__in=LINGO_GRAPH_IDS,
                legacyid__in=subject_uris[
                    batch_start : batch_start + SUBJECT_URI_LOOKUP_BATCH_SIZE
                ],
            ).values_list("legacyid", "resourceinstanceid")
        )
    return resource_ids_by_subject_uri


def prepare_resources_for_reimport(resources, overwrite_option):
    """Return the resources to load and the ids of existing ones being replaced.

    Ignore drops every resource that already exists. Overwrite keeps them but
    refuses resources whose lifecycle state does not allow editing, and drops
    incoming tiles outside the SKOS-sourced nodegroups wherever the resource
    already has a tile in that nodegroup.
    """
    existing_resource_ids = set(
        ResourceInstance.objects.filter(
            graph_id__in=LINGO_GRAPH_IDS,
            resourceinstanceid__in=[
                resource["resourceinstanceid"] for resource in resources
            ],
        ).values_list("resourceinstanceid", flat=True)
    )
    if not existing_resource_ids:
        return resources, set()

    if normalize_overwrite_option(overwrite_option) == IGNORE:
        resources_to_load = [
            resource
            for resource in resources
            if resource["resourceinstanceid"] not in existing_resource_ids
        ]
        return resources_to_load, set()

    raise_if_any_resource_is_uneditable(existing_resource_ids)

    existing_nodegroup_aliases = find_nodegroup_aliases_with_tiles(
        existing_resource_ids
    )
    for resource in resources:
        resource_id = resource["resourceinstanceid"]
        if resource_id not in existing_resource_ids:
            continue
        resource["tile_data"] = [
            mock_tile
            for mock_tile in resource["tile_data"]
            if next(iter(mock_tile)) in SKOS_SOURCED_NODEGROUP_ALIASES
            or next(iter(mock_tile)) not in existing_nodegroup_aliases[resource_id]
        ]
    return resources, existing_resource_ids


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


def delete_skos_sourced_tiles(resource_ids, edit_log_transaction_id=None):
    """Remove the tiles an overwrite replaces.

    With `edit_log_transaction_id`, each deleted tile gets a "tile delete" edit
    log entry under that transaction, alongside the "tile create" entries the
    staged save writes for their replacements. A load that bypasses staging
    writes no edit log, so it passes none.

    Deleting through the ORM also removes the resource relationships those
    tiles hold, which a raw delete would leave behind. The deferred foreign key
    checks the delete queues are run straight away, because the save that
    follows alters the tiles table, which Postgres refuses while trigger
    events are pending.
    """
    if not resource_ids:
        return
    skos_sourced_nodegroup_ids = [
        nodegroup_id
        for nodegroup_id, alias in find_nodegroup_aliases_by_id().items()
        if alias in SKOS_SOURCED_NODEGROUP_ALIASES
    ]
    tiles_to_delete = TileModel.objects.filter(
        resourceinstance_id__in=resource_ids,
        nodegroup_id__in=skos_sourced_nodegroup_ids,
    )
    if edit_log_transaction_id:
        log_tile_deletions(tiles_to_delete, edit_log_transaction_id)
    tiles_to_delete.delete()
    connection.check_constraints()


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
    userid, loadid, replaced_resource_ids, index=True
):
    """Arches' save_to_tiles, deleting the tiles an overwrite replaces first.

    The deletes and the save share one transaction, so a failed save leaves
    the replaced tiles in place. save_to_tiles cannot provide that from inside
    an outer transaction: re-enabling the tile triggers issues its own COMMIT,
    which would commit the deletes even after staging_to_tile rolled back.
    Here the triggers are disabled and re-enabled inside the transaction, so a
    rollback restores them too.
    """
    try:
        with transaction.atomic(), connection.cursor() as cursor:
            delete_skos_sourced_tiles(
                replaced_resource_ids, edit_log_transaction_id=loadid
            )
            disable_tile_triggers(cursor, loadid)
            log_event_details(cursor, loadid, "done|Saving the tiles...")
            staging_to_tile(loadid)
            # Postgres refuses to alter the tiles table while the inserts'
            # deferred foreign key checks are still pending.
            connection.check_constraints()
            log_event_details(
                cursor, loadid, "done|Reenabling the triggers in the tile table..."
            )
            cursor.execute(
                """
                ALTER TABLE tiles ENABLE TRIGGER __arches_check_excess_tiles_trigger;
                ALTER TABLE tiles ENABLE TRIGGER __arches_trg_update_spatial_attributes;
            """
            )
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
