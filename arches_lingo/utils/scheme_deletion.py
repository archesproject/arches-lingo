import uuid

from django.db import connection, transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import get_language
from django.utils.translation import gettext as _

from arches.app.models.models import (
    File,
    ResourceInstance,
    ResourceXResource,
    TileModel,
)
from arches.app.models.system_settings import settings
from arches.app.utils import task_management

from arches_lingo.const import (
    CONCEPTS_PART_OF_SCHEME_NODEGROUP_ID,
    SCHEMES_GRAPH_ID,
)
from arches_lingo.tasks import remove_deleted_scheme_from_index_task
from arches_lingo.utils.celery_thresholds import get_celery_concept_count_threshold
from arches_lingo.utils.concept_lifecycle import DRAFT_STATE_ID
from arches_lingo.utils.deleted_resource_indexing import (
    remove_deleted_resources_from_search_index,
)


class SchemeDeletionError(Exception):
    pass


class SchemeNotFoundError(SchemeDeletionError):
    pass


def get_concept_ids_in_scheme(scheme_id):
    return (
        TileModel.objects.filter(
            nodegroup_id=CONCEPTS_PART_OF_SCHEME_NODEGROUP_ID,
            **{
                f"data__{CONCEPTS_PART_OF_SCHEME_NODEGROUP_ID}__contains": [
                    {"resourceId": str(scheme_id)}
                ]
            },
        )
        .values("resourceinstance_id")
        .distinct()
    )


def count_concepts_in_scheme(scheme_id):
    return get_concept_ids_in_scheme(scheme_id).count()


def delete_scheme(scheme_id, user):
    """Delete a Draft scheme together with every concept in it.

    Does with set-based SQL what Resource.delete() does one resource at a time:
    references held by resources outside the scheme are removed from their
    tiles, each deletion is recorded in the edit log, and the search index is
    cleaned up once the deletion commits (by a celery worker for a large
    scheme). Returns the number of concepts deleted.

    The scheme row stays locked for the whole transaction, so a second request
    to delete the same scheme waits and then finds nothing to delete.
    """
    with transaction.atomic():
        scheme = lock_scheme(scheme_id)
        if scheme.resource_instance_lifecycle_state_id != DRAFT_STATE_ID:
            raise SchemeDeletionError(_("Only schemes in Draft can be deleted."))

        concept_ids = get_concept_ids_in_scheme(scheme.pk)
        if (
            ResourceInstance.objects.filter(pk__in=concept_ids)
            .exclude(resource_instance_lifecycle_state_id=DRAFT_STATE_ID)
            .exists()
        ):
            raise SchemeDeletionError(
                _(
                    "The scheme has concepts that are not in Draft, so it cannot be deleted."
                )
            )

        # Through the ORM so the post_delete signal removes the stored files.
        File.objects.filter(
            Q(tile__resourceinstance_id__in=concept_ids)
            | Q(tile__resourceinstance_id=scheme.pk)
        ).delete()

        with connection.cursor() as cursor:
            collect_resources_to_delete(cursor, concept_ids, scheme.pk)
            referencing_resource_ids = remove_references_from_outside(cursor)
            record_deletions_in_edit_log(cursor, user)
            deleted_resource_ids = delete_collected_resources(cursor)

        transaction.on_commit(
            lambda: clean_up_search_index(
                deleted_resource_ids, referencing_resource_ids
            )
        )
    return len(deleted_resource_ids) - 1


def lock_scheme(scheme_id):
    try:
        return ResourceInstance.objects.select_for_update().get(
            pk=scheme_id, graph_id=SCHEMES_GRAPH_ID
        )
    except ResourceInstance.DoesNotExist:
        raise SchemeNotFoundError(_("Scheme not found."))


def collect_resources_to_delete(cursor, concept_ids, scheme_id):
    concept_ids_sql, concept_ids_parameters = concept_ids.query.sql_with_params()
    cursor.execute("DROP TABLE IF EXISTS resource_to_delete")
    cursor.execute(
        f"""
        CREATE TEMP TABLE resource_to_delete ON COMMIT DROP AS
        SELECT concept.resourceinstance_id AS id FROM ({concept_ids_sql}) concept
        UNION
        SELECT %s::uuid
        """,
        [*concept_ids_parameters, str(scheme_id)],
    )
    cursor.execute("CREATE INDEX ON resource_to_delete (id)")
    cursor.execute("ANALYZE resource_to_delete")


def remove_references_from_outside(cursor):
    """Strip references to the deleted resources from the tiles of resources
    that are not being deleted, and return the ids of those resources."""
    cursor.execute(
        """
        SELECT relation.resourcexid
        FROM resource_x_resource relation
        WHERE relation.resourceinstanceidto IN (SELECT id FROM resource_to_delete)
          AND relation.resourceinstanceidfrom NOT IN (SELECT id FROM resource_to_delete)
        """
    )
    relationship_ids = [relationship_id for (relationship_id,) in cursor.fetchall()]
    referencing_resource_ids = set()
    for relationship in ResourceXResource.objects.filter(
        pk__in=relationship_ids
    ).select_related("tile", "node"):
        referencing_resource_ids.add(relationship.from_resource_id)
        relationship.delete(deletedResourceId=relationship.to_resource_id)
    return referencing_resource_ids


def record_deletions_in_edit_log(cursor, user):
    cursor.execute(
        """
        INSERT INTO edit_log (
            editlogid, transactionid, resourceclassid, resourceinstanceid,
            edittype, note, timestamp, userid, user_email, user_firstname,
            user_lastname, user_username
        )
        SELECT gen_random_uuid(), %(transaction_id)s, resource.graphid::text,
               resource.resourceinstanceid::text, 'delete',
               coalesce(resource.name ->> %(language)s,
                        resource.name ->> %(default_language)s, ''),
               %(timestamp)s, %(user_id)s, %(user_email)s, %(user_first_name)s,
               %(user_last_name)s, %(user_username)s
        FROM resource_instances resource
        WHERE resource.resourceinstanceid IN (SELECT id FROM resource_to_delete)
        """,
        {
            "transaction_id": uuid.uuid4(),
            "language": get_language() or settings.LANGUAGE_CODE,
            "default_language": settings.LANGUAGE_CODE,
            "timestamp": timezone.now(),
            "user_id": str(getattr(user, "id", "")),
            "user_email": getattr(user, "email", ""),
            "user_first_name": getattr(user, "first_name", ""),
            "user_last_name": getattr(user, "last_name", ""),
            "user_username": getattr(user, "username", ""),
        },
    )


def delete_collected_resources(cursor):
    for statement in (
        """DELETE FROM resource_x_resource
            WHERE resourceinstanceidfrom IN (SELECT id FROM resource_to_delete)
               OR resourceinstanceidto IN (SELECT id FROM resource_to_delete)""",
        "DELETE FROM geojson_geometries WHERE resourceinstanceid IN (SELECT id FROM resource_to_delete)",
        "DELETE FROM tiles WHERE resourceinstanceid IN (SELECT id FROM resource_to_delete)",
        "DELETE FROM resource_identifiers WHERE resourceid_id IN (SELECT id FROM resource_to_delete)",
        "DELETE FROM concept_identifier_counters WHERE scheme_resource_instance_id IN (SELECT id FROM resource_to_delete)",
        "DELETE FROM scheme_uri_templates WHERE scheme_resource_instance_id IN (SELECT id FROM resource_to_delete)",
        "DELETE FROM scheme_attributions WHERE scheme_resource_instance_id IN (SELECT id FROM resource_to_delete)",
    ):
        cursor.execute(statement)

    cursor.execute(
        """DELETE FROM resource_instances
            WHERE resourceinstanceid IN (SELECT id FROM resource_to_delete)
        RETURNING resourceinstanceid"""
    )
    return [str(resource_id) for (resource_id,) in cursor.fetchall()]


def clean_up_search_index(deleted_resource_ids, referencing_resource_ids):
    """Hand a large cleanup to a celery worker; removing tens of thousands of
    resources from the index takes minutes."""
    referencing_resource_ids = [
        str(resource_id) for resource_id in referencing_resource_ids
    ]
    if (
        len(deleted_resource_ids) > get_celery_concept_count_threshold()
        and task_management.check_if_celery_available()
    ):
        remove_deleted_scheme_from_index_task.apply_async(
            args=[deleted_resource_ids, referencing_resource_ids]
        )
    else:
        remove_deleted_resources_from_search_index(
            deleted_resource_ids, referencing_resource_ids
        )
