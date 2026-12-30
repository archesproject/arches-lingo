from http import HTTPStatus

from django.views.generic import View

from arches.app.utils.response import JSONErrorResponse, JSONResponse

from arches_lingo.etl_modules.lingo_resource_exporter import LingoResourceExporter
from arches_lingo.mixins.permissions import LingoExportMixin
from arches_lingo.permissions import is_authenticated_user
from arches_lingo.utils.anonymous_exports import remember_anonymous_export


class ThesaurusExportView(LingoExportMixin, View):
    """Start a thesaurus export for users with export permission.

    Exports are also reachable through the core Arches ETL manager, but that view
    requires membership in the Resource Editor group. This endpoint lets Lingo
    editors/admins, members of the Lingo Exporter group, and (if configured)
    anonymous users export without also needing a core Arches group.
    """

    def post(self, request):
        exporter = LingoResourceExporter(request=request)
        response = exporter.start(request)
        if not is_authenticated_user(request.user):
            remember_anonymous_export(request.session, exporter.loadid)

        if not response["success"]:
            http_status = response.pop("http_status", HTTPStatus.INTERNAL_SERVER_ERROR)
            return JSONErrorResponse(content=response, status=http_status)

        export_result = {"result": response["data"], "status": response["status"]}
        if "file" in response:
            export_result["file"] = response["file"]
        return JSONResponse(export_result)
