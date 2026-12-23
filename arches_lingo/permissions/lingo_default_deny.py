from django.contrib.auth.models import User
from django.db.models import Exists, OuterRef, Q

from arches.app.models.models import Node, NodeGroup, ResourceInstance
from arches.app.permissions.arches_default_deny import (
    ArchesDefaultDenyPermissionFramework,
)
from arches.app.permissions.arches_permission_base import (
    CachedObjectPermissionChecker,
    PermissionBackend,
)
from arches.app.search.elasticsearch_dsl_builder import Bool, Terms

from arches_lingo.const import LINGO_GRAPH_IDS
from arches_lingo.permissions import (
    anonymous_access_allowed,
    is_authenticated_user,
    is_lingo_admin,
    is_lingo_editor,
)
from arches_lingo.utils.concept_lifecycle import LOCKED_STATE_ID

VIEW_PERMISSION = "view_resourceinstance"
EDIT_PERMISSIONS = ["change_resourceinstance", "delete_resourceinstance"]
RESOURCE_PERMISSION_BY_NODEGROUP_PERMISSION = {
    "read_nodegroup": VIEW_PERMISSION,
    "write_nodegroup": "change_resourceinstance",
    "delete_nodegroup": "delete_resourceinstance",
}


def get_lingo_resource_permissions(user):
    if is_lingo_editor(user):
        return [VIEW_PERMISSION, *EDIT_PERMISSIONS]
    if is_authenticated_user(user) or anonymous_access_allowed():
        return [VIEW_PERMISSION]
    return []


def is_locked(resource):
    lifecycle_state_id = getattr(resource, "resource_instance_lifecycle_state_id", None)
    return lifecycle_state_id == LOCKED_STATE_ID


def user_has_lingo_resource_permission(user, resource_permission):
    if resource_permission == VIEW_PERMISSION and is_authenticated_user(user):
        return True
    return resource_permission in get_lingo_resource_permissions(user)


def get_lingo_nodegroup_ids(user):
    # Kept on the user, as Django does with permissions, so that a request
    # checking many nodegroups looks these up once and never sees an old set.
    if not hasattr(user, "_lingo_nodegroup_ids"):
        user._lingo_nodegroup_ids = frozenset(
            Node.objects.filter(graph_id__in=LINGO_GRAPH_IDS).values_list(
                "nodegroup_id", flat=True
            )
        )
    return user._lingo_nodegroup_ids


class LingoPermissionBackend(PermissionBackend):
    """
    Applies Lingo's rules to nodegroups in Lingo's graphs that have no explicit
    permissions, since Lingo's users need not belong to a core Arches group.
    """

    def has_perm(self, user_obj, perm, obj=None):
        if super().has_perm(user_obj, perm, obj):
            return True
        resource_permission = RESOURCE_PERMISSION_BY_NODEGROUP_PERMISSION.get(
            perm.rpartition(".")[2]
        )
        return (
            isinstance(obj, NodeGroup)
            and resource_permission is not None
            and obj.pk in get_lingo_nodegroup_ids(user_obj)
            and not CachedObjectPermissionChecker(user_obj, obj).get_perms(obj)
            and user_has_lingo_resource_permission(user_obj, resource_permission)
        )


class LingoDefaultDenyPermissionFramework(ArchesDefaultDenyPermissionFramework):
    """
    Default deny, except that access to resources in Lingo's graphs follows
    Lingo's own rules (see ReadOnlyOrLingoEditor) instead of per-resource grants.
    """

    def get_permission_backend(self):
        return LingoPermissionBackend()

    def user_is_resource_reviewer(self, user, *, resource=None, graph=None):
        # Core saves other users' edits as provisional, which Lingo doesn't show.
        # Core search passes the resource's id as the resource.
        graph_id = getattr(resource, "graph_id", None) or getattr(graph, "pk", None)
        # Core lets any reviewer change a lifecycle state; only admins may unlock.
        if (
            str(graph_id) in LINGO_GRAPH_IDS
            and is_lingo_editor(user)
            and (not is_locked(resource) or is_lingo_admin(user))
        ):
            return True
        return super().user_is_resource_reviewer(user, resource=resource, graph=graph)

    def get_default_permissions(
        self, user_or_group=None, model=None, all_permissions=False
    ):
        default_permissions = super().get_default_permissions(
            user_or_group, model, all_permissions=all_permissions
        )
        # Core's permissions tab leaves all_permissions off, and can't change
        # access that it is told is a default.
        if (
            all_permissions
            and isinstance(user_or_group, User)
            and isinstance(model, ResourceInstance)
            and str(model.graph_id) in LINGO_GRAPH_IDS
        ):
            return [
                *default_permissions,
                *get_lingo_resource_permissions(user_or_group),
            ]
        return default_permissions

    def filter_resource_queryset(
        self,
        user,
        queryset,
        resourceinstance_field="resourceinstanceid",
        permission="models.view_resourceinstance",
    ):
        permission_codename = permission.rpartition(".")[2]
        if user.is_superuser or (
            permission_codename not in get_lingo_resource_permissions(user)
        ):
            return super().filter_resource_queryset(
                user, queryset, resourceinstance_field, permission
            )

        permitted_resource_ids = self.get_permitted_resourceinstance_ids(
            user, permission
        )
        is_lingo_resource = Exists(
            ResourceInstance.objects.filter(
                pk=OuterRef(resourceinstance_field), graph_id__in=LINGO_GRAPH_IDS
            )
        )
        return queryset.filter(
            Q(**{f"{resourceinstance_field}__in": permitted_resource_ids})
            | is_lingo_resource
        )

    def get_allowed_instances(
        self, user, search_engine=None, allresources=False, resources=None
    ):
        # The search index only knows about per-resource grants.
        resource_instances = ResourceInstance.objects.all()
        if resources is not None:
            resource_instances = resource_instances.filter(pk__in=resources)
        return [
            str(resource_id)
            for resource_id in self.filter_resource_queryset(
                user, resource_instances
            ).values_list("pk", flat=True)
        ]

    def get_permission_search_filter(self, user):
        granted_resources = super().get_permission_search_filter(user)
        if VIEW_PERMISSION not in get_lingo_resource_permissions(user):
            return granted_resources
        permitted_resources = Bool()
        permitted_resources.should(granted_resources)
        permitted_resources.should(Terms(field="graph_id", terms=LINGO_GRAPH_IDS))
        # Merging queries pools their "should" clauses, so a bare "should" here
        # could be satisfied by one of the search's own clauses instead.
        return Bool().filter(permitted_resources)

    def get_search_ui_permissions(self, user, search_result, groups):
        search_ui_permissions = super().get_search_ui_permissions(
            user, search_result, groups
        )
        if search_result["_source"].get("graph_id") in LINGO_GRAPH_IDS:
            lingo_permissions = get_lingo_resource_permissions(user)
            # Core returns a list here when the resource grants the user access.
            search_ui_permissions["can_read"] = (
                bool(search_ui_permissions["can_read"])
                or VIEW_PERMISSION in lingo_permissions
            )
            # Core's resource editor also requires the Resource Editor group.
            search_ui_permissions["can_edit"] |= (
                "change_resourceinstance" in lingo_permissions
                and self.user_is_resource_editor(user)
            )
        return search_ui_permissions
