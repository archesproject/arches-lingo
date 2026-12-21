from http import HTTPStatus

from django.utils.translation import gettext as _
from django.views.generic import View

from arches.app.etl_modules.base_import_module import FileValidationError
from arches.app.utils.response import JSONErrorResponse, JSONResponse

from arches_lingo.mixins.permissions import LingoEditorMixin
from arches_lingo.utils.thesaurus_import import import_thesaurus_file


class ThesaurusImportView(LingoEditorMixin, View):
    """Import a SKOS file for Lingo editors.

    Imports are also reachable through the core Arches ETL manager, but that
    view requires the core Resource Editor and Resource Reviewer permissions.
    """

    def post(self, request):
        thesaurus_file = request.FILES.get("file")
        if thesaurus_file is None:
            return JSONErrorResponse(
                title=_("Import failed"),
                message=_("No file uploaded. Please provide a SKOS file."),
                status=HTTPStatus.BAD_REQUEST,
            )
        overwrite_option = request.POST.get("overwrite_option", "").strip()
        if not overwrite_option:
            return JSONErrorResponse(
                title=_("Import failed"),
                message=_(
                    "No overwrite option provided. Choose whether to overwrite or ignore existing schemes and concepts."
                ),
                status=HTTPStatus.BAD_REQUEST,
            )
        try:
            import_result = import_thesaurus_file(
                request.user, thesaurus_file, overwrite_option
            )
        except ValueError as error:
            return JSONErrorResponse(
                title=_("Import failed"),
                message=str(error),
                status=HTTPStatus.BAD_REQUEST,
            )

        if not import_result["success"]:
            status = import_result.get("http_status", HTTPStatus.INTERNAL_SERVER_ERROR)
            if isinstance(import_result.get("data"), FileValidationError):
                status = import_result["data"].code
            return JSONErrorResponse(
                title=_("Import failed"),
                message=str(import_result["message"]),
                status=status,
            )
        return JSONResponse(
            {"result": import_result["data"], "load_id": import_result["load_id"]}
        )
