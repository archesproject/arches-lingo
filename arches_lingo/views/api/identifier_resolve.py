from django.http import Http404, JsonResponse
from django.views import View

from arches_lingo.mixins.permissions import AnonymousAccessMixin
from arches_lingo.utils.identifier_resolution import (
    is_resolvable_for_user,
    resolve_concept_uri,
    resolve_identifier_route,
)


def resolved_resource_response(resource_id, user):
    if resource_id is None or not is_resolvable_for_user(resource_id, user):
        raise Http404()
    return JsonResponse({"resourceinstanceid": str(resource_id)})


class IdentifierResolveView(AnonymousAccessMixin, View):
    def get(self, request, scheme_identifier, concept_identifier=None):
        resource_id = resolve_identifier_route(scheme_identifier, concept_identifier)
        return resolved_resource_response(resource_id, request.user)


class ConceptURILookupView(AnonymousAccessMixin, View):
    def get(self, request, **kwargs):
        uri = request.GET.get("uri", "").strip()
        if not uri:
            raise Http404()
        return resolved_resource_response(resolve_concept_uri(uri), request.user)
