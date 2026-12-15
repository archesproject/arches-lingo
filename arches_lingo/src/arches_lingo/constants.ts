import type { Component, InjectionKey, Ref } from "vue";
import type { Language } from "@/arches_vue_components/types.ts";
import type { Concept, RdfExportFormat } from "@/arches_lingo/types.ts";

export const ERROR = "error";
export const SUCCESS = "success";
export const INFO = "info";
export const WARN = "warn";
export const DANGER = "danger";
export const SECONDARY = "secondary";
export const CONTRAST = "contrast";
export const EDIT = "edit";
export const VIEW = "view";
export const OPEN_EDITOR = "openEditor";
export const UPDATED = "updated";
export const NEW = "new";
export const MAXIMIZE = "maximize";
export const MAXIMIZED = "maximized";
export const MINIMIZE = "minimize";
export const MINIMIZED = "minimized";
export const CLOSE = "close";
export const CLOSED = "closed";
export const NEW_CONCEPT = "newConcept";
export const DELETE = "delete";
export const DEPRECATE = "deprecate";
export const STRATEGY_REPARENT = "reparent";
export const STRATEGY_DELETE_CHILDREN = "delete_children";
export const STRATEGY_ORPHAN = "orphan";
export const STRATEGY_REPARENT_TO_SURVIVOR = "reparent_to_survivor";
export const CONCEPT_TYPE_NODE_ALIAS = "type";
export const SCHEME_ALIAS = "scheme";
export const LABEL_LANGUAGE_NODE_ALIAS =
    "appellative_status_ascribed_name_language";
export const LABEL_RELATION_NODE_ALIAS = "appellative_status_ascribed_relation";
export const NOTE_LANGUAGE_NODE_ALIAS = "statement_language";

export const LABEL_TYPE_LIST_ID = "deb847fc-f4c3-4e82-be19-04641579f129";
export const NOTE_TYPE_LIST_ID = "aba2a0b4-75a4-45ba-8b57-021f3ca92a6a";
export const CONCEPT_TYPE_LIST_ID = "4f9b2c82-59c6-4173-99ea-2a6bfbab6aa2";

export const DEFAULT_TOAST_LIFE = 5000;
export const DEFAULT_ERROR_TOAST_LIFE = 8000;
export const QUEUED_EXPORT_TOAST_LIFE = 10000;

export const SEARCH_RESULTS_PER_PAGE = 25;
export const SEARCH_RESULT_ITEM_SIZE = 50;

export const MAIN_CONTENT_ID = "main-content";
export const HIERARCHY_PANEL_ID = "hierarchy-panel";

// OpenVue Message hard-codes role="alert"; pt binds after it, so these win.
export const STATIC_NOTE_PASS_THROUGH = {
    root: { role: "note", "aria-live": "off" },
};
export const STATUS_MESSAGE_PASS_THROUGH = {
    root: { role: "status", "aria-live": "polite" },
};
export const NARROW_SCREEN_MEDIA_QUERY = "(max-width: 960px)";
export const SHORT_VIEWPORT_MEDIA_QUERY = "(max-height: 40rem)";

export const FALLBACK_LANGUAGE: Language = {
    code: "en",
    default_direction: "ltr",
    id: 0,
    isdefault: true,
    name: "English",
    scope: "system",
};
export const ARROW_KEYS = new Set([
    "ArrowUp",
    "ArrowDown",
    "ArrowLeft",
    "ArrowRight",
]);

// Icons
export const CONCEPT_ICON = "pi pi-tag";
export const GUIDE_TERM_ICON = "pi pi-angle-double-right";
export const HIERARCHY_NAME_ICON = "pi pi-sitemap";
export const SCHEME_ICON = "pi pi-folder";
export const TOP_CONCEPT_ICON = "pi pi-arrow-circle-up";
export const GET_AS_ICON = "pi pi-download";

export const DRAFT_LIFECYCLE_STATE_ID = "0e7f8c6d-1f7b-4c2a-9a0c-2b9e0d6c8f11";
export const EDITING_LIFECYCLE_STATE_ID =
    "b3a6a0d2-2b5c-4c2f-9d6c-0c2a5b7d1e8f";
export const PUBLISHED_LIFECYCLE_STATE_ID =
    "6b0f1a7b-5b3d-4b2a-8a5b-7c3a1b0f2d9e";
export const RETIRED_LIFECYCLE_STATE_ID =
    "9d2e1c0b-7a6b-4b3d-8c1a-0f2d9e6b0a7c";
export const LOCKED_LIFECYCLE_STATE_ID = "c9f7e3d1-2a5b-4c8d-9e6f-3b0a1d2e4f7c";

// Mirrors PUBLICLY_DEREFERENCEABLE_STATE_IDS in utils/concept_lifecycle.py.
export const PUBLICLY_DEREFERENCEABLE_LIFECYCLE_STATE_IDS = [
    PUBLISHED_LIFECYCLE_STATE_ID,
    LOCKED_LIFECYCLE_STATE_ID,
    RETIRED_LIFECYCLE_STATE_ID,
];

export const MULTILINE_RENDER_CONTEXT = "multiline";

// URIs
export const GUIDE_TERM_URI = "http://vocab.getty.edu/page/aat/300386700";
export const HIERARCHY_NAME_URI =
    "http://vocab.getty.edu/ontology#HierarchyNode";
export const SKOS_PREF_LABEL_URI =
    "http://www.w3.org/2004/02/skos/core#prefLabel";
export const SKOS_ALT_LABEL_URI =
    "http://www.w3.org/2004/02/skos/core#altLabel";

export const RDF_EXPORT_FORMATS: RdfExportFormat[] = [
    { token: "jsonld", label: "JSON-LD", extension: "jsonld" },
    { token: "turtle", label: "Turtle", extension: "ttl" },
    { token: "nt", label: "N-Triples", extension: "nt" },
    { token: "xml", label: "RDF/XML", extension: "rdf" },
];

// Injection keys
export const openPanelComponentKey = Symbol() as InjectionKey<
    (
        component: Component,
        componentName: string,
        sectionTitle: string,
        graphSlug?: string,
        nodegroupAlias?: string,
    ) => void
>;
export const displayedRowKey = Symbol() as InjectionKey<Ref<Concept | null>>;

// The Explore panel's state, which follows the user from page to page.
export const PRESERVED_QUERY_PARAMS = [
    "filter",
    "sort",
    "hierarchy",
    "lifecycle",
];
