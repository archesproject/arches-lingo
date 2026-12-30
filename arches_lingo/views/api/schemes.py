from http import HTTPStatus

from django.db import models
from django.db.models import Count
from django.utils.translation import gettext as _
from django.views.generic import View

from arches.app.models.models import Language, TileModel
from arches.app.utils.response import JSONErrorResponse, JSONResponse

from arches.extensions.querysets.models import ResourceTileTree

from arches_lingo.const import CONCEPT_NAME_NODEGROUP, CONCEPT_NAME_LANGUAGE_NODE
from arches_lingo.mixins.permissions import AnonymousAccessMixin, LingoEditorMixin
from arches_lingo.utils.concept_builder import ConceptBuilder
from arches_lingo.utils.scheme_deletion import (
    SchemeDeletionError,
    SchemeDeletionNeedsCeleryError,
    SchemeNotFoundError,
    count_concepts_in_scheme,
    delete_scheme,
)


class SchemeResourceView(AnonymousAccessMixin, View):
    def get(self, request, pk):
        scheme_id = str(pk)
        include_top_concepts = request.GET.get("include_top_concepts") == "true"

        builder = ConceptBuilder(concept_ids=[])
        builder.populate_schemes([scheme_id])

        scheme = builder.lookup_scheme(scheme_id)
        if scheme is None:
            return JSONErrorResponse(
                title=_("Scheme not found."),
                message=_("No scheme found with id %(scheme_id)s.")
                % {"scheme_id": scheme_id},
                status=HTTPStatus.NOT_FOUND,
            )

        if include_top_concepts:
            builder.top_concepts_map()
            top_concept_ids = list(builder.top_concepts.get(scheme_id, set()))
            builder.populate_concept_type_sets(top_concept_ids)

        return JSONResponse(
            builder.serialize_scheme(
                scheme,
                children=include_top_concepts,
            )
        )


class SchemeLabelCountView(AnonymousAccessMixin, View):
    def get(self, request, pk):
        scheme_id = str(pk)

        Concept = ResourceTileTree.get_tiles("concept")
        concept_ids = Concept.filter(part_of_scheme__id=scheme_id).values("pk")

        rows = list(
            TileModel.objects.filter(
                nodegroup_id=CONCEPT_NAME_NODEGROUP,
                resourceinstance_id__in=concept_ids,
            )
            .values(lang_code=models.F(f"data__{CONCEPT_NAME_LANGUAGE_NODE}"))
            .annotate(count=Count("tileid"))
            .order_by("-count")
        )

        lang_codes = [row["lang_code"] for row in rows if row["lang_code"]]
        lang_name_map: dict = {}
        if lang_codes:
            for lang_obj in Language.objects.filter(code__in=lang_codes):
                lang_name_map[lang_obj.code] = lang_obj.name or lang_obj.code

        labels_by_language = [
            {
                "language": lang_name_map.get(row["lang_code"], row["lang_code"]),
                "code": row["lang_code"],
                "count": row["count"],
            }
            for row in rows
            if row["lang_code"]
        ]

        return JSONResponse(labels_by_language)


class SchemeDeleteView(LingoEditorMixin, View):
    def get(self, request, pk):
        """Report how many concepts deleting the scheme would also delete."""
        return JSONResponse({"concept_count": count_concepts_in_scheme(pk)})

    def delete(self, request, pk):
        try:
            deleted_concept_count = delete_scheme(pk, request.user)
        except SchemeNotFoundError as error:
            return JSONErrorResponse(
                title=_("Not found"),
                message=str(error),
                status=HTTPStatus.NOT_FOUND,
            )
        except SchemeDeletionNeedsCeleryError as error:
            return JSONErrorResponse(
                title=_("Celery worker required"),
                message=str(error),
                status=HTTPStatus.SERVICE_UNAVAILABLE,
            )
        except SchemeDeletionError as error:
            return JSONErrorResponse(
                title=_("Cannot delete"),
                message=str(error),
                status=HTTPStatus.BAD_REQUEST,
            )
        return JSONResponse({"deleted_concept_count": deleted_concept_count})
