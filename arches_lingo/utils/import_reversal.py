"""Undo a Lingo import, including the tiles an overwrite replaced.

Arches' reversal deletes the resources and tiles a load created but skips its
"tile delete" edit log entries, so on its own it would leave every resource an
overwrite touched without the tiles the load replaced.
"""

import logging
import uuid

from django.db import connection, transaction
from django.db.models import Exists, Min, OuterRef, UUIDField
from django.db.models.functions import Cast
from django.utils import timezone
from django.utils.translation import gettext as _, ngettext

from arches.app.models.models import (
    EditLog,
    LoadEvent,
    ResourceInstance,
    ResourceXResource,
    TileModel,
)
from arches.app.utils.transaction import reverse_edit_log_entries

from arches_lingo.functions.reciprocal_relationship import (
    reciprocal_delete_suspended,
)
from arches_lingo.utils.aat.deferred_indexing import index_resources

logger = logging.getLogger(__name__)

RESTORED_TILE_NOTE = "restored by undoing a SKOS import overwrite"


class LoadReversalError(Exception):
    pass


def find_undo_refusal(loadid):
    """Return why undoing the load would lose work or do nothing, or None."""
    load_entries = EditLog.objects.filter(transactionid=loadid)
    if not load_entries.exists():
        return _(
            "This load has no entries in the edit log, so there is nothing to "
            "undo. A load run with --bypass-staging writes no edit log and "
            "cannot be undone."
        )
    edited_resource_count = count_resources_edited_since_load(load_entries)
    if edited_resource_count:
        return ngettext(
            "{count} resource this load changed has been edited since, and "
            "undoing the load would lose those edits.",
            "{count} resources this load changed have been edited since, and "
            "undoing the load would lose those edits.",
            edited_resource_count,
        ).format(count=edited_resource_count)
    linking_resource_count = count_outside_resources_linking_to_load(load_entries)
    if linking_resource_count:
        return ngettext(
            "{count} resource outside this load links to resources the load "
            "created, and undoing the load would break those links.",
            "{count} resources outside this load link to resources the load "
            "created, and undoing the load would break those links.",
            linking_resource_count,
        ).format(count=linking_resource_count)
    return None


def count_resources_edited_since_load(load_entries):
    """Count the load's resources that hold edits its undo would discard."""
    load_started_writing = load_entries.aggregate(started=Min("timestamp"))["started"]
    undone_load_ids = LoadEvent.objects.filter(status="unloaded").values("loadid")
    tiles_created_by_undone_loads = EditLog.objects.filter(
        transactionid__in=undone_load_ids,
        edittype="tile create",
        tileinstanceid__isnull=False,
    ).values("tileinstanceid")
    return (
        EditLog.objects.filter(
            resource_still_exists(),
            resourceinstanceid__in=load_entries.values("resourceinstanceid"),
            timestamp__gt=load_started_writing,
        )
        .exclude(transactionid__in=load_entries.values("transactionid"))
        .exclude(transactionid__in=undone_load_ids)
        .exclude(tileinstanceid__in=tiles_created_by_undone_loads)
        .exclude(note=RESTORED_TILE_NOTE)
        .values("resourceinstanceid")
        .distinct()
        .count()
    )


def count_outside_resources_linking_to_load(load_entries):
    resource_id = Cast("resourceinstanceid", UUIDField())
    changed_resource_ids = load_entries.filter(
        resourceinstanceid__isnull=False
    ).values_list(resource_id)
    return (
        ResourceXResource.objects.filter(
            to_resource__in=changed_resource_ids.filter(edittype="create"),
            from_resource__isnull=False,
        )
        .exclude(from_resource__in=changed_resource_ids)
        .values("from_resource")
        .distinct()
        .count()
    )


def resource_still_exists():
    return Exists(
        ResourceInstance.objects.filter(
            pk=Cast(OuterRef("resourceinstanceid"), UUIDField())
        )
    )


def reverse_load_restoring_replaced_tiles(loadid):
    # Checked here as well as when the user asks, because a Celery worker can
    # start the undo some time later.
    refusal = find_undo_refusal(loadid)
    if refusal:
        LoadEvent.objects.filter(loadid=loadid).update(
            error_message=_("Not undone: {error}").format(error=refusal)
        )
        raise LoadReversalError(refusal)

    previous_status = (
        LoadEvent.objects.filter(loadid=loadid).values_list("status", flat=True).get()
    )
    LoadEvent.objects.filter(loadid=loadid).update(status="reversing")
    try:
        with transaction.atomic():
            # The load wrote its tiles without running graph functions, so
            # removing them must not delete relationship counterparts either.
            with reciprocal_delete_suspended():
                reversed_change_count = reverse_edit_log_entries(loadid)
            raise_if_tiles_created_by_load_remain(loadid)
            restored_resource_ids = restore_tiles_deleted_by_load(loadid)
            mark_load_unloaded(loadid, reversed_change_count)
    except Exception as error:
        LoadEvent.objects.filter(loadid=loadid).update(
            status=previous_status,
            error_message=_("Not undone: {error}").format(error=error),
        )
        # Arches' reversal updates the search index as it goes, and the
        # rollback does not bring those documents back.
        index_resources(resource_ids_changed_by_load(loadid), log=logger.info)
        raise
    index_resources(
        restored_resource_ids, recalculate_descriptors=True, log=logger.info
    )


def resource_ids_changed_by_load(loadid):
    return list(
        EditLog.objects.filter(transactionid=loadid)
        .values_list("resourceinstanceid", flat=True)
        .distinct()
    )


def raise_if_tiles_created_by_load_remain(loadid):
    """Stop before restoring anything if Arches' reversal left tiles behind.

    It reports a database error by logging it and returning, and restoring the
    replaced tiles next to the replacements would duplicate them.
    """
    created_tile_ids = EditLog.objects.filter(
        transactionid=loadid, edittype="tile create"
    ).values_list("tileinstanceid", flat=True)
    if TileModel.objects.filter(tileid__in=list(created_tile_ids)).exists():
        raise LoadReversalError(
            _("Some of the tiles this load created could not be removed.")
        )


def restore_tiles_deleted_by_load(loadid):
    """Recreate every tile the load's "tile delete" entries describe.

    Tiles keep their id, resource, nodegroup, data, parent and sort order. The
    tile triggers stay on, so a restored tile still has to fit its nodegroup's
    cardinality. Tiles of a resource deleted since the load stay deleted.
    Returns the ids of the resources whose tiles were restored.
    """
    deletion_entries = EditLog.objects.filter(
        resource_still_exists(),
        transactionid=loadid,
        edittype="tile delete",
    )
    restoration_transaction_id = uuid.uuid4()
    restored_at = timezone.now()
    restored_tile_ids = []
    restored_resource_ids = set()
    restoration_log_entries = []
    for deletion_entry in deletion_entries.iterator():
        placement = deletion_entry.newvalue or {}
        TileModel(
            tileid=deletion_entry.tileinstanceid,
            resourceinstance_id=deletion_entry.resourceinstanceid,
            nodegroup_id=deletion_entry.nodegroupid,
            parenttile_id=placement.get("parenttile_id"),
            sortorder=placement.get("sortorder"),
            data=deletion_entry.oldvalue,
        ).save()
        restored_tile_ids.append(deletion_entry.tileinstanceid)
        restored_resource_ids.add(deletion_entry.resourceinstanceid)
        restoration_log_entries.append(
            EditLog(
                resourceclassid=deletion_entry.resourceclassid,
                resourceinstanceid=deletion_entry.resourceinstanceid,
                nodegroupid=deletion_entry.nodegroupid,
                tileinstanceid=deletion_entry.tileinstanceid,
                edittype="tile create",
                newvalue=deletion_entry.oldvalue,
                timestamp=restored_at,
                note=RESTORED_TILE_NOTE,
                transactionid=restoration_transaction_id,
            )
        )
    EditLog.objects.bulk_create(restoration_log_entries)
    refresh_resource_relationships(restored_tile_ids)
    return list(restored_resource_ids)


def refresh_resource_relationships(tile_ids):
    """Rebuild the resource relationships the overwrite's delete removed."""
    with connection.cursor() as cursor:
        for tile_id in tile_ids:
            cursor.execute(
                "SELECT __arches_refresh_tile_resource_relationships(%s::uuid)",
                [tile_id],
            )
        cursor.execute("CALL __arches_update_resource_x_resource_with_graphids();")


def mark_load_unloaded(loadid, reversed_change_count):
    with connection.cursor() as cursor:
        cursor.execute(
            """
            UPDATE load_event
               SET status = %s,
                   load_details = load_details::jsonb
                       || jsonb_build_object('resources_removed', %s::integer)
             WHERE loadid = %s
            """,
            ("unloaded", reversed_change_count, loadid),
        )
