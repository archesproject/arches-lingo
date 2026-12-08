from django.conf import settings
from django.views.generic import View

from arches.app.utils.response import JSONResponse

from arches_lingo.mixins.permissions import AnonymousAccessMixin
from arches_lingo.utils.resource_list import (
    get_paginated_resource_summaries,
    get_resource_reference_count,
)

DEFAULT_RESOURCE_LIST_PAGE_SIZE = 25


def get_resource_list_page_size():
    return getattr(settings, "RESOURCE_LIST_PAGE_SIZE", DEFAULT_RESOURCE_LIST_PAGE_SIZE)


class SourcesListView(AnonymousAccessMixin, View):
    def get(self, request):
        search_term = request.GET.get("search", "")
        limit = int(request.GET.get("limit", get_resource_list_page_size()))
        offset = int(request.GET.get("offset", 0))
        resource_ids = request.GET.getlist("ids") or None

        data = get_paginated_resource_summaries(
            ["textual_work"],
            search_term=search_term,
            limit=limit,
            offset=offset,
            resource_ids=resource_ids,
        )
        return JSONResponse(data)


class ContributorsListView(AnonymousAccessMixin, View):
    def get(self, request):
        search_term = request.GET.get("search", "")
        limit = int(request.GET.get("limit", get_resource_list_page_size()))
        offset = int(request.GET.get("offset", 0))
        resource_ids = request.GET.getlist("ids") or None

        data = get_paginated_resource_summaries(
            ["person_system", "group"],
            search_term=search_term,
            limit=limit,
            offset=offset,
            resource_ids=resource_ids,
        )
        return JSONResponse(data)


class ResourceReferenceCountView(AnonymousAccessMixin, View):
    def get(self, request, resourceid):
        count = get_resource_reference_count(resourceid)
        return JSONResponse({"count": count})
