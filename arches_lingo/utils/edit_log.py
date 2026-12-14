import uuid
from datetime import timezone

from django.utils.translation import gettext as _

from arches.app.models import models
from arches.app.models.card import Card
from arches.app.models.tile import Tile

from arches_lingo.const import EDIT_TYPE_LABELS
from arches_lingo.permissions import is_lingo_admin


def build_permitted_edit_log(resource_instance, user):
    """Return a list of serialized edit dicts for resource_instance, filtered by user permissions.

    Editors' names and email addresses are shown only to Lingo admins and superusers;
    everyone else sees the username.
    """
    edits = models.EditLog.objects.filter(
        resourceinstanceid=str(resource_instance.pk)
    ).order_by("timestamp")

    card_name_by_nodegroup_id = {
        str(card.nodegroup_id): card.name
        for card in Card.objects.filter(graph=resource_instance.graph)
    }

    nodegroups_by_id = models.NodeGroup.objects.filter(
        pk__in=[uuid.UUID(edit.nodegroupid) for edit in edits if edit.nodegroupid]
    ).in_bulk()

    may_see_editor_personal_details = is_lingo_admin(user)

    permitted_edits = []
    for edit in edits:
        if edit.nodegroupid:
            nodegroup = nodegroups_by_id.get(uuid.UUID(edit.nodegroupid))
            if nodegroup and not user.has_perm("read_nodegroup", nodegroup):
                continue

        serialized_edit = {
            "editlogid": str(edit.editlogid),
            "transactionid": str(edit.transactionid) if edit.transactionid else None,
            "edittype": edit.edittype,
            "edittype_label": EDIT_TYPE_LABELS.get(edit.edittype, edit.edittype),
            "timestamp": edit.timestamp.isoformat() if edit.timestamp else None,
            "userid": edit.userid,
            "user_username": edit.user_username,
            "nodegroupid": edit.nodegroupid,
            "tileinstanceid": edit.tileinstanceid,
            "card_name": (
                card_name_by_nodegroup_id.get(edit.nodegroupid)
                if edit.nodegroupid
                else None
            ),
            "note": edit.note,
        }
        if may_see_editor_personal_details:
            serialized_edit["user_firstname"] = edit.user_firstname
            serialized_edit["user_lastname"] = edit.user_lastname
            serialized_edit["user_email"] = edit.user_email
        permitted_edits.append(serialized_edit)

    return permitted_edits


def revert_resource_to_timestamp(resourceid, target_timestamp, request):
    """Revert all tiles for resourceid to their state at target_timestamp.

    target_timestamp may be naive (interpreted as UTC) or timezone-aware.
    Returns a list of error strings. An empty list means full success.
    """
    if target_timestamp.tzinfo is None:
        target_timestamp = target_timestamp.replace(tzinfo=timezone.utc)

    all_tile_edits_chronological = list(
        models.EditLog.objects.filter(
            resourceinstanceid=str(resourceid),
            tileinstanceid__isnull=False,
        )
        .exclude(tileinstanceid="")
        .order_by("timestamp")
    )

    affected_tile_ids = {
        edit.tileinstanceid
        for edit in all_tile_edits_chronological
        if edit.timestamp is not None
        and edit.timestamp.replace(tzinfo=edit.timestamp.tzinfo or timezone.utc)
        > target_timestamp
    }

    # Build a nodegroup depth map so parent tiles are processed before their
    # children — otherwise a child tile that needs recreation will fail because
    # its parent hasn't been restored yet.
    tileid_to_nodegroupid = {
        edit.tileinstanceid: edit.nodegroupid
        for edit in all_tile_edits_chronological
        if edit.nodegroupid
    }
    unique_nodegroup_ids = set(tileid_to_nodegroupid.values())
    nodegroups_by_id = {
        str(ng.pk): ng
        for ng in models.NodeGroup.objects.filter(pk__in=unique_nodegroup_ids)
    }

    def _nodegroup_depth(tileid):
        nodegroup = nodegroups_by_id.get(tileid_to_nodegroupid.get(tileid, ""))
        depth = 0
        while nodegroup and nodegroup.parentnodegroup_id:
            depth += 1
            nodegroup = nodegroups_by_id.get(str(nodegroup.parentnodegroup_id))
        return depth

    errors = []
    for tileid in sorted(affected_tile_ids, key=_nodegroup_depth):
        tile_edits_at_or_before_target = [
            edit
            for edit in all_tile_edits_chronological
            if edit.tileinstanceid == tileid
            and edit.timestamp is not None
            and edit.timestamp.replace(tzinfo=edit.timestamp.tzinfo or timezone.utc)
            <= target_timestamp
        ]

        last_edit_before_target = (
            tile_edits_at_or_before_target[-1]
            if tile_edits_at_or_before_target
            else None
        )

        if (
            last_edit_before_target is None
            or last_edit_before_target.edittype == "tile delete"
        ):
            # Tile either didn't exist yet or was already deleted at the target time.
            error = _delete_tile_by_id(tileid, request)
        else:
            error = _revert_tile_to_state_at_edit(
                tileid, last_edit_before_target, resourceid, request
            )

        if error:
            errors.append(error)

    return errors


def _delete_tile_by_id(tileid, request):
    """Delete a tile. Silently ignores DoesNotExist. Returns an error string on unexpected failure."""
    try:
        Tile.objects.get(pk=tileid).delete(request=request)
    except Tile.DoesNotExist:
        pass
    except Exception as deletion_error:
        return str(deletion_error)
    return None


def _revert_tile_to_state_at_edit(tileid, last_edit_before_target, resourceid, request):
    """Revert a tile to the state captured in last_edit_before_target.

    If the tile no longer exists (deleted after the target timestamp), recreates it.
    Returns an error string on failure, or None on success.
    """
    if not last_edit_before_target.newvalue:
        return None

    try:
        tile = Tile.objects.get(pk=tileid)
        tile.data = last_edit_before_target.newvalue
        tile.save(request=request)
    except Tile.DoesNotExist:
        return _recreate_deleted_tile_from_edit_log_entry(
            tileid, last_edit_before_target, resourceid, request
        )
    except Exception as update_error:
        return _("Failed to update tile %(tileid)s: %(error)s") % {
            "tileid": tileid,
            "error": str(update_error),
        }
    return None


def _recreate_deleted_tile_from_edit_log_entry(
    tileid, last_edit_before_target, resourceid, request
):
    """Recreate a tile that was deleted after the target timestamp.

    For nested tiles the parent tile is looked up by its nodegroup within the
    resource; if no parent tile can be found the recreation fails with an error.
    Returns an error string on failure, or None on success.
    """
    try:
        nodegroup = models.NodeGroup.objects.get(pk=last_edit_before_target.nodegroupid)

        parent_tile_id = None
        if nodegroup.parentnodegroup_id is not None:
            parent_tile = Tile.objects.filter(
                resourceinstance_id=str(resourceid),
                nodegroup_id=nodegroup.parentnodegroup_id,
            ).first()
            if parent_tile is None:
                return _(
                    "Cannot restore nested tile %(tileid)s: "
                    "no parent tile exists for nodegroup %(nodegroupid)s."
                ) % {
                    "tileid": tileid,
                    "nodegroupid": str(nodegroup.parentnodegroup_id),
                }
            parent_tile_id = parent_tile.tileid

        tile = Tile()
        tile.tileid = uuid.UUID(tileid)
        tile.resourceinstance_id = str(resourceid)
        tile.nodegroup_id = last_edit_before_target.nodegroupid
        tile.parenttile_id = parent_tile_id
        tile.data = last_edit_before_target.newvalue
        tile.save(request=request)
    except Exception as creation_error:
        return _("Failed to restore tile %(tileid)s: %(error)s") % {
            "tileid": tileid,
            "error": str(creation_error),
        }
    return None
