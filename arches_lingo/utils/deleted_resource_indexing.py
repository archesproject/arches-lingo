import logging

from arches.app.models.models import ResourceInstance
from arches.app.models.resource import Resource
from arches.app.models.system_settings import settings
from arches.app.utils import import_class_from_string
from arches.app.utils.index_database import index_resources_using_singleprocessing

from arches_lingo.utils.aat.deferred_indexing import remove_resources_from_index

logger = logging.getLogger(__name__)


def remove_deleted_resources_from_search_index(
    deleted_resource_ids, resource_ids_to_reindex
):
    """Remove resources deleted without Resource.delete() from every search
    index, and reindex the resources that changed alongside them, such as
    those that referenced the deleted ones."""
    if deleted_resource_ids:
        remove_resources_from_index(deleted_resource_ids, log=logger.info)
        deleted_resources = [
            ResourceInstance(pk=resource_id) for resource_id in deleted_resource_ids
        ]
        for custom_index in settings.ELASTICSEARCH_CUSTOM_INDEXES:
            import_class_from_string(custom_index["module"])(
                custom_index["name"]
            ).delete_resources(resources=deleted_resources)
    if resource_ids_to_reindex:
        index_resources_using_singleprocessing(
            resources=Resource.objects.filter(pk__in=resource_ids_to_reindex),
            quiet=True,
        )
