from django.db.models import Q

from arches.app.models.models import ResourceInstance
from arches.app.models.resource import Resource
from arches.app.utils import task_management
from arches.app.utils.index_database import index_resources_using_singleprocessing

from arches_lingo.const import SCHEMES_GRAPH_ID
from arches_lingo.utils.celery_thresholds import (
    CONCEPT_COUNT_THRESHOLD_SETTING,
    celery_unavailable_message,
    get_celery_concept_count_threshold,
)
from arches_lingo.utils.concept_lifecycle import RETIRED_STATE_ID
from arches_lingo.utils.scheme_deletion import get_concept_ids_in_scheme


class SchemeLifecycleChangeNeedsCeleryError(ValueError):
    pass


def count_concepts_cascaded_to(scheme_id):
    """Concepts a scheme lifecycle change carries along: every one not retired."""
    return (
        ResourceInstance.objects.filter(pk__in=get_concept_ids_in_scheme(scheme_id))
        .exclude(resource_instance_lifecycle_state_id=RETIRED_STATE_ID)
        .count()
    )


def is_too_large_for_a_request(concept_count):
    return concept_count > get_celery_concept_count_threshold()


def refuse_lifecycle_change_without_celery(sender, instance, **kwargs):
    """pre_save receiver: refuse a scheme lifecycle change before it is saved
    when the cascade would be too large to reindex inside the request and no
    Celery worker is available.

    Core saves the scheme's new state before running lifecycle handlers, so the
    handler itself is too late to refuse without leaving the scheme changed.
    """
    if str(instance.graph_id) != SCHEMES_GRAPH_ID or instance._state.adding:
        return
    stored_state_id = (
        ResourceInstance.objects.filter(pk=instance.pk)
        .values_list("resource_instance_lifecycle_state_id", flat=True)
        .first()
    )
    if stored_state_id in (None, instance.resource_instance_lifecycle_state_id):
        return
    if (
        is_too_large_for_a_request(count_concepts_cascaded_to(instance.pk))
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
