from itertools import batched

from django.utils import timezone

from arches.app.models.models import (
    EditLog,
    ResourceInstance,
    ResourceInstanceLifecycleState,
)

EDIT_LOG_BATCH_SIZE = 5000


def record_deletions(resource_ids, user, transaction_id):
    """Write a `delete` edit-log row for each resource, before it is deleted
    without going through Resource.delete()."""
    timestamp = timezone.now()
    resources = (
        ResourceInstance.objects.filter(pk__in=resource_ids)
        .only("pk", "graph_id", "name")
        .iterator(chunk_size=EDIT_LOG_BATCH_SIZE)
    )
    for resource_batch in batched(resources, EDIT_LOG_BATCH_SIZE):
        EditLog.objects.bulk_create(
            build_edit_log_entry(
                resource.pk,
                resource.graph_id,
                edit_type="delete",
                user=user,
                transaction_id=transaction_id,
                timestamp=timestamp,
                note=str(resource.name or ""),
            )
            for resource in resource_batch
        )


def record_lifecycle_state_changes(resource_ids, new_state_id, user, transaction_id):
    """Write an edit-log row, in the form core's lifecycle API writes, for each
    resource whose lifecycle state is about to be set with a bulk update."""
    state_labels_by_id = {
        state.pk: f"{state.name} ({state.pk})"
        for state in ResourceInstanceLifecycleState.objects.all()
    }
    timestamp = timezone.now()
    changing_resources = (
        ResourceInstance.objects.filter(pk__in=resource_ids)
        .exclude(resource_instance_lifecycle_state_id=new_state_id)
        .values_list("pk", "graph_id", "resource_instance_lifecycle_state_id")
        .iterator(chunk_size=EDIT_LOG_BATCH_SIZE)
    )
    for resource_batch in batched(changing_resources, EDIT_LOG_BATCH_SIZE):
        EditLog.objects.bulk_create(
            build_edit_log_entry(
                resource_id,
                graph_id,
                edit_type="update_resource_instance_lifecycle_state",
                user=user,
                transaction_id=transaction_id,
                timestamp=timestamp,
                oldvalue=state_labels_by_id.get(current_state_id),
                newvalue=state_labels_by_id.get(new_state_id),
            )
            for resource_id, graph_id, current_state_id in resource_batch
        )


def build_edit_log_entry(
    resource_id, graph_id, edit_type, user, transaction_id, timestamp, **values
):
    edit_log_entry = EditLog(
        resourceclassid=graph_id,
        resourceinstanceid=str(resource_id),
        edittype=edit_type,
        timestamp=timestamp,
        userid=str(getattr(user, "id", "") or ""),
        user_email=getattr(user, "email", ""),
        user_firstname=getattr(user, "first_name", ""),
        user_lastname=getattr(user, "last_name", ""),
        user_username=getattr(user, "username", ""),
        **values,
    )
    if transaction_id is not None:
        edit_log_entry.transactionid = transaction_id
    return edit_log_entry
