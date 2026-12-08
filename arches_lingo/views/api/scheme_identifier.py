from http import HTTPStatus

from django.utils.translation import gettext as _

from arches.app.models.models import ResourceIdentifier
from arches.app.models.tile import Tile as TileModel
from arches.app.utils.betterJSONSerializer import JSONDeserializer
from arches.app.utils.response import JSONResponse, JSONErrorResponse
from arches.app.views.api import APIBase

from arches.extensions.controlled_lists.models import ListItem

from arches_lingo.const import (
    SCHEME_IDENTIFIER_NODEGROUP,
    SCHEME_IDENTIFIER_CONTENT_NODE,
    SCHEME_IDENTIFIER_LABEL_NODE,
    SCHEME_IDENTIFIER_TYPE_NODE,
    SCHEME_IDENTIFIER_TYPE_LIST_ITEM_ID,
)
from arches_lingo.mixins.permissions import LingoEditorMixin
from arches_lingo.permissions import is_lingo_admin
from arches_lingo.utils.identifier_resolution import (
    is_scheme_identifier_used_by_another_scheme,
)
from arches_lingo.utils.scheme_lock import is_scheme_locked


class SchemeIdentifierView(LingoEditorMixin, APIBase):
    def post(self, request, scheme_resource_instance_id):
        if is_scheme_locked(scheme_resource_instance_id) and not is_lingo_admin(
            request.user
        ):
            return JSONErrorResponse(
                title=_("Scheme is locked."),
                message=_("This scheme is locked and cannot be edited."),
                status=HTTPStatus.LOCKED,
            )

        request_json = JSONDeserializer().deserialize(request.body)
        identifier = request_json.get("identifier", "")

        if not identifier:
            return JSONErrorResponse("identifier is required", status=400)

        if is_scheme_identifier_used_by_another_scheme(
            identifier, scheme_resource_instance_id
        ):
            return JSONErrorResponse(
                title=_("Identifier is already in use."),
                message=_(
                    "Another scheme already uses the identifier %(identifier)s. "
                    "Choose a different identifier."
                )
                % {"identifier": identifier},
                status=HTTPStatus.CONFLICT,
            )

        resource_identifier, _identifier_was_created = (
            ResourceIdentifier.objects.update_or_create(
                resourceid_id=scheme_resource_instance_id,
                source="arches-lingo",
                defaults={
                    "identifier": identifier,
                    "identifier_type": "identifier",
                },
            )
        )

        tile_data = {
            SCHEME_IDENTIFIER_CONTENT_NODE: identifier,
            SCHEME_IDENTIFIER_LABEL_NODE: None,
            SCHEME_IDENTIFIER_TYPE_NODE: [
                ListItem.objects.get(
                    pk=SCHEME_IDENTIFIER_TYPE_LIST_ITEM_ID
                ).build_tile_value()
            ],
        }

        tile, created = TileModel.objects.get_or_create(
            resourceinstance_id=scheme_resource_instance_id,
            nodegroup_id=SCHEME_IDENTIFIER_NODEGROUP,
            defaults={"data": tile_data},
        )
        if not created:
            tile.data = tile_data
            tile.save()

        return JSONResponse(
            {"id": resource_identifier.id, "identifier": resource_identifier.identifier}
        )
