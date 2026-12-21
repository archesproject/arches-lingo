"""Resolve a user's concept set or advanced search query to the concepts it
holds, for features that act on a whole set or search at once."""

from http import HTTPStatus

from django.utils.translation import gettext as _

from arches_lingo.models import ConceptSet
from arches_lingo.utils.advanced_search import AdvancedSearchEvaluator


class ConceptScopeError(Exception):
    """A concept set or search query that cannot be resolved; its message is
    safe to send back to the user."""

    def __init__(self, message, http_status=HTTPStatus.BAD_REQUEST):
        super().__init__(message)
        self.http_status = http_status


def get_user_concept_set(concept_set_id, user):
    try:
        return ConceptSet.objects.get(pk=concept_set_id, user=user)
    except (ConceptSet.DoesNotExist, TypeError, ValueError):
        raise ConceptScopeError(
            _("That concept set was not found."), http_status=HTTPStatus.NOT_FOUND
        )


def is_empty_search_query(query):
    return "facet" not in query and not query.get("conditions")


def get_search_query_concept_ids(query, user):
    """Return a queryset of the ids of the concepts a search query matches.

    A query with no conditions matches every concept, so it is refused.
    """
    if not isinstance(query, dict):
        raise ConceptScopeError(_("The search query must be an object."))
    if is_empty_search_query(query):
        raise ConceptScopeError(_("Add at least one search condition."))
    return AdvancedSearchEvaluator(user=user).evaluate(query)
