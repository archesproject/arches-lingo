from http import HTTPStatus

from django.db import transaction
from django.utils.translation import gettext as _
from django.views.generic import View

from arches.app.models.models import ResourceInstanceLifecycleState
from arches.app.models.resource import Resource
from arches.app.utils.response import JSONErrorResponse, JSONResponse

from arches_lingo.mixins.permissions import LingoAdminMixin
from arches_lingo.utils.concept_lifecycle import (
    EDITING_STATE_ID,
    LOCKED_STATE_ID,
    RETIRED_STATE_ID,
)
from arches_lingo.utils.scheme_lifecycle_cascade import (
    SchemeLifecycleChangeNeedsCeleryError,
)


class SchemeLockView(LingoAdminMixin, View):
    def post(self, request, pk):
        try:
            scheme = Resource.objects.select_related(
                "resource_instance_lifecycle_state"
            ).get(pk=pk)
        except Resource.DoesNotExist:
            return JSONErrorResponse(
                title=_("Not found"),
                message=_("Scheme not found."),
                status=HTTPStatus.NOT_FOUND,
            )

        if scheme.resource_instance_lifecycle_state_id == RETIRED_STATE_ID:
            return JSONErrorResponse(
                title=_("Cannot lock"),
                message=_("Retired schemes cannot be locked."),
                status=HTTPStatus.BAD_REQUEST,
            )

        return change_scheme_lifecycle_state(
            request, scheme, LOCKED_STATE_ID, JSONResponse({"locked": True})
        )


class SchemeUnlockView(LingoAdminMixin, View):
    def post(self, request, pk):
        try:
            scheme = Resource.objects.select_related(
                "resource_instance_lifecycle_state"
            ).get(pk=pk)
        except Resource.DoesNotExist:
            return JSONErrorResponse(
                title=_("Not found"),
                message=_("Scheme not found."),
                status=HTTPStatus.NOT_FOUND,
            )

        if scheme.resource_instance_lifecycle_state_id != LOCKED_STATE_ID:
            return JSONErrorResponse(
                title=_("Not locked"),
                message=_("This scheme is not currently locked."),
                status=HTTPStatus.BAD_REQUEST,
            )

        return change_scheme_lifecycle_state(
            request, scheme, EDITING_STATE_ID, JSONResponse({"locked": False})
        )


def change_scheme_lifecycle_state(request, scheme, new_state_id, success_response):
    current_state = scheme.resource_instance_lifecycle_state
    scheme.resource_instance_lifecycle_state = (
        ResourceInstanceLifecycleState.objects.get(pk=new_state_id)
    )
    try:
        # The lifecycle handler can refuse after the scheme's new state is
        # saved; the transaction rolls that save back with it.
        with transaction.atomic():
            scheme.save(
                request=request,
                should_update_resource_instance_lifecycle_state=True,
                current_resource_instance_lifecycle_state=current_state,
            )
    except SchemeLifecycleChangeNeedsCeleryError as error:
        return JSONErrorResponse(
            title=_("Celery worker required"),
            message=str(error),
            status=HTTPStatus.SERVICE_UNAVAILABLE,
        )
    return success_response
