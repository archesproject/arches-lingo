import uuid
from http import HTTPStatus

from django.db import transaction
from django.utils.translation import gettext as _
from django.views.generic import View

from arches.app.models.models import ResourceInstance
from arches.app.utils.response import JSONErrorResponse, JSONResponse

from arches_lingo.mixins.permissions import LingoEditorMixin
from arches_lingo.permissions import is_lingo_admin
from arches_lingo.utils.concept_lifecycle import (
    VALID_STRATEGIES,
    get_narrower_ids,
    index_concepts_in_transaction,
    retire_concept,
    unretire_concept,
    unretire_concepts_in_scheme,
)
from arches_lingo.utils.scheme_lock import is_concept_in_locked_scheme, is_scheme_locked


class ConceptRetireView(LingoEditorMixin, View):
    def post(self, request, pk):
        try:
            concept = ResourceInstance.objects.get(pk=pk)
        except ResourceInstance.DoesNotExist:
            return JSONErrorResponse(
                title=_("Not found"),
                message=_("Concept not found."),
                status=HTTPStatus.NOT_FOUND,
            )

        if is_concept_in_locked_scheme(str(pk)) and not is_lingo_admin(request.user):
            return JSONErrorResponse(
                title=_("Scheme is locked."),
                message=_("This concept's scheme is locked and cannot be edited."),
                status=HTTPStatus.LOCKED,
            )

        strategy = request.GET.get("strategy")

        if get_narrower_ids(str(pk)) and strategy not in VALID_STRATEGIES:
            return JSONErrorResponse(
                title=_("Strategy required"),
                message=_(
                    "This concept has children. Provide a strategy: "
                    "reparent, delete_children, or orphan."
                ),
                status=HTTPStatus.BAD_REQUEST,
            )

        edit_transaction_id = uuid.uuid4()
        with transaction.atomic():
            retire_concept(
                concept,
                strategy,
                edit_transaction_id=edit_transaction_id,
                user=request.user,
            )

        index_concepts_in_transaction(edit_transaction_id)
        return JSONResponse({"retired": True})


class ConceptUnretireView(LingoEditorMixin, View):
    def post(self, request, pk):
        try:
            concept = ResourceInstance.objects.get(pk=pk)
        except ResourceInstance.DoesNotExist:
            return JSONErrorResponse(
                title=_("Not found"),
                message=_("Concept not found."),
                status=HTTPStatus.NOT_FOUND,
            )

        if is_concept_in_locked_scheme(str(pk)) and not is_lingo_admin(request.user):
            return JSONErrorResponse(
                title=_("Scheme is locked."),
                message=_("This concept's scheme is locked and cannot be edited."),
                status=HTTPStatus.LOCKED,
            )

        cascade = request.GET.get("cascade", "").lower() == "true"

        edit_transaction_id = uuid.uuid4()
        with transaction.atomic():
            unretire_concept(
                concept,
                cascade,
                user=request.user,
                edit_transaction_id=edit_transaction_id,
            )

        index_concepts_in_transaction(edit_transaction_id)
        return JSONResponse({"unretired": True})


class SchemeUnretireConceptsView(LingoEditorMixin, View):
    def post(self, request, pk):
        try:
            ResourceInstance.objects.get(pk=pk)
        except ResourceInstance.DoesNotExist:
            return JSONErrorResponse(
                title=_("Not found"),
                message=_("Scheme not found."),
                status=HTTPStatus.NOT_FOUND,
            )

        if is_scheme_locked(pk) and not is_lingo_admin(request.user):
            return JSONErrorResponse(
                title=_("Scheme is locked."),
                message=_("This scheme is locked and cannot be edited."),
                status=HTTPStatus.LOCKED,
            )

        edit_transaction_id = uuid.uuid4()
        with transaction.atomic():
            unretire_concepts_in_scheme(pk, request.user, edit_transaction_id)

        index_concepts_in_transaction(edit_transaction_id)
        return JSONResponse({"unretired": True})
