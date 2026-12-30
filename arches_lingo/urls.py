from django.conf import settings
from django.conf.urls.static import static
from django.urls import include, path

from arches_lingo.views.root import LingoRootView
from arches_lingo.views.api.dereference import DereferenceableResourceView
from arches_lingo.views.api.concepts import (
    ConceptAncestorsView,
    ConceptChildrenView,
    ConceptDeleteView,
    ConceptTreeView,
    ValueSearchView,
    ConceptResourceView,
    ConceptRelationshipView,
    ConceptMissingTranslationsView,
)
from arches_lingo.views.api.lifecycle import LifecycleStatesView
from arches_lingo.views.api.dashboard import DashboardStatsView
from arches_lingo.views.api.edit_log import ResourceEditLogAPIView
from arches_lingo.views.api.export import ThesaurusExportView
from arches_lingo.views.api.thesaurus_import import ThesaurusImportView
from arches_lingo.views.api.schemes import (
    SchemeDeleteView,
    SchemeLabelCountView,
    SchemeResourceView,
)
from arches_lingo.views.api.advanced_search import (
    AdvancedSearchView,
    AdvancedSearchOptionsView,
    ConceptSetDetailView,
    ConceptSetListView,
    ConceptSetMembersView,
    SavedSearchDetailView,
    SavedSearchListView,
)
from arches_lingo.views.api.schemes import SchemeResourceView
from arches_lingo.views.api.generic import (
    LingoResourceDetailView,
    LingoResourceListCreateView,
    LingoTileDetailView,
    LingoTileListCreateView,
)
from arches_lingo.views.api.concept_identifier_counter import (
    ConceptIdentifierCounterView,
)
from arches_lingo.views.api.scheme_identifier import SchemeIdentifierView
from arches_lingo.views.api.scheme_uri_template import (
    SchemeURITemplateView,
)
from arches_lingo.views.api.scheme_attribution import SchemeAttributionView
from arches_lingo.views.api.concept_lifecycle import (
    ConceptRetireView,
    ConceptUnretireView,
    SchemeUnretireConceptsView,
)
from arches_lingo.views.api.concept_matching import (
    ConceptMatchCandidateListView,
    ConceptMatchLinkView,
    ConceptMatchRunDetailView,
    ConceptMatchRunListView,
)
from arches_lingo.views.api.concept_merge import (
    ConceptMergeHistoryView,
    ConceptMergePreviewView,
    ConceptMergeView,
)
from arches_lingo.views.api.notifications import LingoNotificationView
from arches_lingo.views.api.openrefine_round_trip import (
    MatchLinkImportApplyView,
    MatchLinkImportDetailView,
    MatchLinkImportPreviewView,
    ReconciliationWorksheetView,
)
from arches_lingo.views.api.reconciliation import (
    ReconciliationPreviewView,
    ReconciliationPropertyProposalView,
    ReconciliationServiceView,
    ReconciliationSuggestView,
)
from arches_lingo.views.api.scheme_lock import SchemeLockView, SchemeUnlockView
from arches_lingo.views.api.settings import AppSettingsView
from arches_lingo.views.api.identifier_resolve import (
    ConceptURILookupView,
    IdentifierResolveView,
)
from arches_lingo.views.api.resource_list import (
    ContributorsListView,
    ResourceReferenceCountView,
    SourcesListView,
)
from arches_lingo.views.api.user_profile import (
    ChangePasswordAPIView,
    LingoUserView,
    UserProfileAPIView,
)

handler400 = "arches.app.views.main.custom_400"
handler403 = "arches.app.views.main.custom_403"
handler404 = "arches_lingo.views.root.lingo_not_found"
handler500 = "arches.app.views.main.custom_500"

urlpatterns = [
    path("", LingoRootView.as_view(), name="root"),
    path("dashboard", LingoRootView.as_view(), name="dashboard"),
    path("login", LingoRootView.as_view(), name="login"),
    path("advanced-search", LingoRootView.as_view(), name="advanced-search"),
    path("concept-matches", LingoRootView.as_view(), name="concept-matches"),
    # Lets a link to a run be opened or reloaded directly.
    path(
        "concept-matches/<int:run_id>",
        LingoRootView.as_view(),
        name="concept-match-run",
    ),
    path("schemes", LingoRootView.as_view(), name="schemes"),
    # Identity URIs: content-negotiated. Browsers get the SPA; machines requesting
    # an RDF representation (Accept header or ?format=) get SKOS for the resource.
    path("scheme/<uuid:id>", DereferenceableResourceView.as_view(), name="scheme"),
    path("scheme/new", LingoRootView.as_view(), name="new-scheme"),
    path("concept/<uuid:id>", DereferenceableResourceView.as_view(), name="concept"),
    path("concept/new", LingoRootView.as_view(), name="new-concept"),
    path(
        "schemes/<slug:scheme_identifier>",
        DereferenceableResourceView.as_view(),
        name="scheme-by-identifier",
    ),
    path(
        "schemes/<slug:scheme_identifier>/concepts/<slug:concept_identifier>",
        DereferenceableResourceView.as_view(),
        name="concept-by-identifier",
    ),
    path("sources", LingoRootView.as_view(), name="sources"),
    path("source/<uuid:id>", LingoRootView.as_view(), name="source"),
    path("contributors", LingoRootView.as_view(), name="contributors"),
    path("contributor/<uuid:id>", LingoRootView.as_view(), name="contributor"),
    path("profile", LingoRootView.as_view(), name="profile"),
    path(
        "api/lingo/user-profile",
        UserProfileAPIView.as_view(),
        name="api-lingo-user-profile",
    ),
    path(
        "api/lingo/user",
        LingoUserView.as_view(),
        name="api-lingo-user",
    ),
    path(
        "api/lingo/settings",
        AppSettingsView.as_view(),
        name="api-lingo-settings",
    ),
    # Must precede the generic api/lingo/<slug:graph> routes, which would
    # otherwise capture these paths as graph slugs.
    path(
        "api/lingo/reconcile",
        ReconciliationServiceView.as_view(),
        name="api-lingo-reconcile",
    ),
    path(
        "api/lingo/reconcile/suggest/<slug:suggest_kind>",
        ReconciliationSuggestView.as_view(),
        name="api-lingo-reconcile-suggest",
    ),
    path(
        "api/lingo/reconcile/properties",
        ReconciliationPropertyProposalView.as_view(),
        name="api-lingo-reconcile-properties",
    ),
    path(
        "api/lingo/reconcile/preview",
        ReconciliationPreviewView.as_view(),
        name="api-lingo-reconcile-preview",
    ),
    path(
        "api/lingo/reconciliation-worksheet",
        ReconciliationWorksheetView.as_view(),
        name="api-lingo-reconciliation-worksheet",
    ),
    path(
        "api/lingo/match-link-imports/preview",
        MatchLinkImportPreviewView.as_view(),
        name="api-lingo-match-link-import-preview",
    ),
    path(
        "api/lingo/match-link-imports/<int:pk>/apply",
        MatchLinkImportApplyView.as_view(),
        name="api-lingo-match-link-import-apply",
    ),
    path(
        "api/lingo/match-link-imports/<int:pk>",
        MatchLinkImportDetailView.as_view(),
        name="api-lingo-match-link-import",
    ),
    path(
        "api/lingo/schemes/<slug:scheme_identifier>/reconcile",
        ReconciliationServiceView.as_view(),
        name="api-lingo-scheme-reconcile",
    ),
    path(
        "api/lingo/schemes/<slug:scheme_identifier>/reconcile/suggest/<slug:suggest_kind>",
        ReconciliationSuggestView.as_view(),
        name="api-lingo-scheme-reconcile-suggest",
    ),
    path(
        "api/lingo/change-password",
        ChangePasswordAPIView.as_view(),
        name="api-lingo-change-password",
    ),
    path(
        "api/lingo/dashboard",
        DashboardStatsView.as_view(),
        name="api-lingo-dashboard",
    ),
    path(
        "api/lingo/export",
        ThesaurusExportView.as_view(),
        name="api-lingo-export",
    ),
    path(
        "api/lingo/import",
        ThesaurusImportView.as_view(),
        name="api-lingo-import",
    ),
    path(
        "api/lingo/concepts/missing-translations",
        ConceptMissingTranslationsView.as_view(),
        name="api-lingo-missing-translations",
    ),
    path(
        "api/lingo/concepts/resolve-uri",
        ConceptURILookupView.as_view(),
        name="api-lingo-concept-uri-resolve",
    ),
    path("api/concept-tree", ConceptTreeView.as_view(), name="api-concepts"),
    path(
        "api/concept-tree/children/<uuid:concept_id>",
        ConceptChildrenView.as_view(),
        name="api-concept-children",
    ),
    path(
        "api/concept-tree/ancestors/<uuid:concept_id>",
        ConceptAncestorsView.as_view(),
        name="api-concept-ancestors",
    ),
    path(
        "api/lingo/lifecycle-states",
        LifecycleStatesView.as_view(),
        name="api-lingo-lifecycle-states",
    ),
    path("api/search", ValueSearchView.as_view(), name="api-search"),
    path(
        "api/scheme/<uuid:scheme_resource_instance_id>/concept-identifier-counter",
        ConceptIdentifierCounterView.as_view(),
        name="api-concept-identifier-counter",
    ),
    path(
        "api/scheme/<uuid:scheme_resource_instance_id>/identifier",
        SchemeIdentifierView.as_view(),
        name="api-scheme-identifier",
    ),
    path(
        "api/scheme/<uuid:scheme_resource_instance_id>/url-template",
        SchemeURITemplateView.as_view(),
        name="api-scheme-url-template",
    ),
    path(
        "api/scheme/<uuid:scheme_resource_instance_id>/attribution",
        SchemeAttributionView.as_view(),
        name="api-scheme-attribution",
    ),
    path(
        "api/lingo/scheme-resource",
        SchemeResourceView.as_view(),
        name="api-lingo-scheme-resource",
    ),
    path(
        "api/advanced-search",
        AdvancedSearchView.as_view(),
        name="api-advanced-search",
    ),
    path(
        "api/advanced-search/options",
        AdvancedSearchOptionsView.as_view(),
        name="api-advanced-search-options",
    ),
    path(
        "api/saved-searches",
        SavedSearchListView.as_view(),
        name="api-saved-searches",
    ),
    path(
        "api/saved-searches/<int:pk>",
        SavedSearchDetailView.as_view(),
        name="api-saved-search-detail",
    ),
    path(
        "api/concept-sets",
        ConceptSetListView.as_view(),
        name="api-concept-sets",
    ),
    path(
        "api/concept-sets/<int:pk>",
        ConceptSetDetailView.as_view(),
        name="api-concept-set-detail",
    ),
    path(
        "api/concept-sets/<int:pk>/members",
        ConceptSetMembersView.as_view(),
        name="api-concept-set-members",
    ),
    path(
        "api/lingo/concept-resources",
        ConceptResourceView.as_view(),
        name="api-lingo-concept-resources",
    ),
    path(
        "api/lingo/concept-relationships",
        ConceptRelationshipView.as_view(),
        name="api-lingo-concept-relationships",
    ),
    path(
        "api/lingo/schemes/<uuid:pk>",
        SchemeResourceView.as_view(),
        name="api-lingo-scheme",
    ),
    path(
        "api/lingo/resource/<uuid:resourceid>/edit-log",
        ResourceEditLogAPIView.as_view(),
        name="api-lingo-edit-log",
    ),
    path(
        "api/lingo/schemes/<uuid:pk>/label-counts",
        SchemeLabelCountView.as_view(),
        name="api-lingo-scheme-label-counts",
    ),
    path(
        "api/lingo/schemes/<uuid:pk>/delete",
        SchemeDeleteView.as_view(),
        name="api-lingo-scheme-delete",
    ),
    path(
        "api/lingo/sources",
        SourcesListView.as_view(),
        name="api-lingo-sources",
    ),
    path(
        "api/lingo/contributors",
        ContributorsListView.as_view(),
        name="api-lingo-contributors",
    ),
    path(
        "api/lingo/resource/<uuid:resourceid>/reference-count",
        ResourceReferenceCountView.as_view(),
        name="api-lingo-resource-reference-count",
    ),
    path(
        "api/lingo/concept/<uuid:pk>/delete",
        ConceptDeleteView.as_view(),
        name="api-concept-delete",
    ),
    path(
        "api/lingo/concept/<uuid:pk>/retire",
        ConceptRetireView.as_view(),
        name="api-concept-retire",
    ),
    path(
        "api/concept-match-runs",
        ConceptMatchRunListView.as_view(),
        name="api-concept-match-runs",
    ),
    path(
        "api/concept-match-runs/<int:pk>",
        ConceptMatchRunDetailView.as_view(),
        name="api-concept-match-run-detail",
    ),
    path(
        "api/concept-match-runs/<int:pk>/candidates",
        ConceptMatchCandidateListView.as_view(),
        name="api-concept-match-candidates",
    ),
    path(
        "api/concept-match-runs/<int:pk>/link",
        ConceptMatchLinkView.as_view(),
        name="api-concept-match-link",
    ),
    path(
        "api/lingo/concept/<uuid:pk>/merge",
        ConceptMergeView.as_view(),
        name="api-concept-merge",
    ),
    path(
        "api/lingo/concept/<uuid:pk>/merge-preview/<uuid:absorbed_pk>",
        ConceptMergePreviewView.as_view(),
        name="api-concept-merge-preview",
    ),
    path(
        "api/lingo/concept/<uuid:pk>/merge-history",
        ConceptMergeHistoryView.as_view(),
        name="api-concept-merge-history",
    ),
    path(
        "api/lingo/concept/<uuid:pk>/unretire",
        ConceptUnretireView.as_view(),
        name="api-concept-unretire",
    ),
    path(
        "api/lingo/scheme/<uuid:pk>/unretire-concepts",
        SchemeUnretireConceptsView.as_view(),
        name="api-scheme-unretire-concepts",
    ),
    path(
        "api/lingo/scheme/<uuid:pk>/lock",
        SchemeLockView.as_view(),
        name="api-scheme-lock",
    ),
    path(
        "api/lingo/scheme/<uuid:pk>/unlock",
        SchemeUnlockView.as_view(),
        name="api-scheme-unlock",
    ),
    path(
        "api/lingo/<slug:graph>",
        LingoResourceListCreateView.as_view(),
        name="api-lingo-resources",
    ),
    path(
        "api/lingo/<slug:graph>/<uuid:pk>",
        LingoResourceDetailView.as_view(),
        name="api-lingo-resource",
    ),
    path(
        "api/lingo/<slug:graph>/<uuid:pk>/<slug:nodegroup_alias>",
        LingoResourceDetailView.as_view(),
        name="api-lingo-resource-partial",
    ),
    path(
        "api/lingo/<slug:graph>/<slug:nodegroup_alias>",
        LingoTileListCreateView.as_view(),
        name="api-lingo-tiles",
    ),
    path(
        "api/lingo/<slug:graph>/<slug:nodegroup_alias>/<uuid:pk>",
        LingoTileDetailView.as_view(),
        name="api-lingo-tile",
    ),
    path(
        "api/lingo/schemes/<slug:scheme_identifier>/resolve",
        IdentifierResolveView.as_view(),
        name="api-lingo-scheme-resolve",
    ),
    path(
        "api/lingo/schemes/<slug:scheme_identifier>/concepts/<slug:concept_identifier>/resolve",
        IdentifierResolveView.as_view(),
        name="api-lingo-concept-resolve",
    ),
    # Replace core's views of the same paths, which come last.
    path(
        "notifications",
        LingoNotificationView.as_view(),
        name="api-lingo-notifications",
    ),
    path(
        "notifications/dismiss",
        LingoNotificationView.as_view(action="dismiss"),
        name="api-lingo-notifications-dismiss",
    ),
    path("", include("arches.extensions.querysets.urls")),
    path("", include("arches.extensions.vue_components.urls")),
    path("", include("arches.extensions.controlled_lists.urls")),
]

# Ensure Arches core urls are superseded by project-level urls
urlpatterns.append(path("", include("arches.urls")))

# Adds URL pattern to serve media files during development
urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

# Only handle i18n routing in active project. This will still handle the routes provided by Arches core and Arches applications,
# but handling i18n routes in multiple places causes application errors.
if settings.ROOT_URLCONF == __name__:
    # Language switching is handled via the django_language cookie rather than
    # URL-based language prefixes. i18n_patterns (which would wrap all URLs with
    # a language code, e.g. /en/scheme/...) is intentionally not used, as it
    # conflicts with cookie-based switching and would break existing URL structures.
    # The i18n/ endpoint is still included to support Django's set_language view.
    urlpatterns.append(path("i18n/", include("django.conf.urls.i18n")))
