from django.db.models import Q

from arches.app.models.resource import Resource
from arches.app.utils import task_management
from arches.app.utils.index_database import index_resources_using_singleprocessing

from arches_lingo.utils.celery_thresholds import (
    CONCEPT_COUNT_THRESHOLD_SETTING,
    celery_unavailable_message,
    get_celery_concept_count_threshold,
)
from arches_lingo.utils.scheme_deletion import get_concept_ids_in_scheme


class SchemeLifecycleChangeNeedsCeleryError(ValueError):
    pass


def is_too_large_for_a_request(concept_count):
    return concept_count > get_celery_concept_count_threshold()


def refuse_lifecycle_change_without_celery(cascaded_concept_count):
    """Refuse a scheme lifecycle change whose cascade is too large to reindex
    inside the request when no Celery worker is available. Raised from the
    lifecycle handler, it rolls back the scheme's own state change too."""
    if (
        is_too_large_for_a_request(cascaded_concept_count)
        and not task_management.check_if_celery_available()
    ):
        raise SchemeLifecycleChangeNeedsCeleryError(
            celery_unavailable_message(CONCEPT_COUNT_THRESHOLD_SETTING)
        )


def reindex_scheme_after_lifecycle_change(scheme_id, new_state_id):
    """Reindex the scheme and the concepts its lifecycle change moved into
    `new_state_id`, which are every concept in that state once the change
    has committed."""
    index_resources_using_singleprocessing(
        resources=Resource.objects.filter(
            Q(pk=scheme_id)
            | Q(
                pk__in=get_concept_ids_in_scheme(scheme_id),
                resource_instance_lifecycle_state_id=new_state_id,
            )
        ),
        quiet=True,
    )
