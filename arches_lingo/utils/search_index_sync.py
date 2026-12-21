from celery import shared_task
from django.db import transaction

from arches.app.utils import task_management

from arches_lingo.utils.celery_thresholds import get_celery_concept_count_threshold
from arches_lingo.utils.deleted_resource_indexing import (
    remove_deleted_resources_from_search_index,
)


def update_search_index(changed_resource_ids=(), deleted_resource_ids=()):
    """Reindex changed resources and remove deleted ones from the search index.

    Hands a large batch to a celery worker, since reindexing or removing tens
    of thousands of resources takes minutes.
    """
    deleted_resource_ids = sorted(
        {str(resource_id) for resource_id in deleted_resource_ids}
    )
    changed_resource_ids = sorted(
        {str(resource_id) for resource_id in changed_resource_ids}
        - set(deleted_resource_ids)
    )

    if (
        len(changed_resource_ids) + len(deleted_resource_ids)
        > get_celery_concept_count_threshold()
        and task_management.check_if_celery_available()
    ):
        update_search_index_task.apply_async(
            args=[deleted_resource_ids, changed_resource_ids]
        )
    else:
        remove_deleted_resources_from_search_index(
            deleted_resource_ids, changed_resource_ids
        )


def update_search_index_on_commit(changed_resource_ids=(), deleted_resource_ids=()):
    changed_resource_ids = list(changed_resource_ids)
    deleted_resource_ids = list(deleted_resource_ids)
    transaction.on_commit(
        lambda: update_search_index(changed_resource_ids, deleted_resource_ids)
    )


@shared_task
def update_search_index_task(deleted_resource_ids, changed_resource_ids):
    remove_deleted_resources_from_search_index(
        deleted_resource_ids, changed_resource_ids
    )
