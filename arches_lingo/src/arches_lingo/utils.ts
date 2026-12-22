import { nextTick } from "vue";

import { routeNames } from "@/arches_lingo/routes.ts";

import { createLingoResource, upsertLingoTile } from "@/arches_lingo/api.ts";
import {
    NEW,
    NEW_CONCEPT,
    CONCEPT_ICON,
    GUIDE_TERM_ICON,
    HIERARCHY_NAME_ICON,
    SCHEME_ICON,
    TOP_CONCEPT_ICON,
    CONCEPT_TYPE_NODE_ALIAS,
    PUBLICLY_DEREFERENCEABLE_LIFECYCLE_STATE_IDS,
    DRAFT_LIFECYCLE_STATE_ID,
    RETIRED_LIFECYCLE_STATE_ID,
} from "@/arches_lingo/constants.ts";
import { fetchTileData } from "@/arches_vue_components/generics/GenericCard/api.ts";
import { getItemLabel } from "@/arches_controlled_lists/utils.ts";
import { buildExternalDomainAliasedNodeData } from "@/arches_vue_components/datatypes/external-domain/utils.ts";

import type { TreeNode } from "openvue/treenode";
import type { Language } from "@/arches_vue_components/types.ts";
import type {
    ExternalDomainAliasedNodeData,
    ExternalDomainOptionId,
} from "@/arches_vue_components/datatypes/external-domain/types.ts";
import type {
    Concept,
    ConceptType,
    IconLabels,
    NodeAndParentInstruction,
    ResourceInstanceResult,
    ResourceDescriptor,
    Scheme,
    SchemeStatement,
    SearchResultItem,
} from "@/arches_lingo/types";
import type { Router } from "vue-router/dist/vue-router";
import type { RouteLocationNormalizedLoaded } from "vue-router";
import type { ConceptInstance } from "@/arches_lingo/types.ts";

export function dataIsScheme(data: Concept | Scheme) {
    return (data as Scheme).top_concepts !== undefined;
}
export function dataIsConcept(data: Concept | Scheme) {
    return !dataIsScheme(data);
}

export function getDisplayedLifecycleStateName(
    item: Concept | Scheme,
): string | undefined {
    const lifecycleStateId = item.resource_instance_lifecycle_state_id;
    const lifecycleStateName = item.resource_instance_lifecycle_state_name;

    if (!lifecycleStateId || !lifecycleStateName) {
        return undefined;
    }
    if (
        dataIsScheme(item) ||
        lifecycleStateId === DRAFT_LIFECYCLE_STATE_ID ||
        lifecycleStateId === RETIRED_LIFECYCLE_STATE_ID
    ) {
        return lifecycleStateName;
    }
    return undefined;
}

export function getConceptIcon(
    item:
        | Concept
        | SearchResultItem
        | {
              guide_term?: boolean;
              hierarchy_name?: boolean;
              top_concept?: boolean;
          },
): string {
    if (item.guide_term) return GUIDE_TERM_ICON;
    if ((item as { hierarchy_name?: boolean }).hierarchy_name)
        return HIERARCHY_NAME_ICON;
    if ((item as { top_concept?: boolean }).top_concept)
        return TOP_CONCEPT_ICON;
    return CONCEPT_ICON;
}

export function getItemIcon(item: Concept | Scheme): string {
    if (dataIsScheme(item)) {
        return SCHEME_ICON;
    }
    return getConceptIcon(item as Concept);
}

export function sortItemsByLabel<LabelableItem extends Concept | Scheme>(
    items: LabelableItem[],
    selectedLanguageCode: string,
    systemLanguageCode: string,
    sortAscending: boolean = true,
    pinnedFirstId?: string,
): LabelableItem[] {
    return [...items].sort((itemA, itemB) => {
        if (pinnedFirstId !== undefined) {
            if (itemA.id === pinnedFirstId) return -1;
            if (itemB.id === pinnedFirstId) return 1;
        }
        const labelA = getItemLabel(
            itemA,
            selectedLanguageCode,
            systemLanguageCode,
        ).value.toLowerCase();
        const labelB = getItemLabel(
            itemB,
            selectedLanguageCode,
            systemLanguageCode,
        ).value.toLowerCase();
        return sortAscending
            ? labelA.localeCompare(labelB)
            : labelB.localeCompare(labelA);
    });
}

export function navigateToSchemeOrConcept(
    router: Router,
    value: Concept | Scheme | typeof NEW_CONCEPT,
    queryParams: { [key: string]: string } = {},
) {
    if (value === NEW_CONCEPT) {
        return router.push({
            name: routeNames.concept,
            params: { id: "new" },
            query: queryParams,
        });
    } else if (dataIsScheme(value)) {
        return router.push({
            name: routeNames.scheme,
            params: { id: value.id },
        });
    } else if (dataIsConcept(value)) {
        return router.push({
            name: routeNames.concept,
            params: { id: value.id },
        });
    }
}

export function treeFromSchemes(
    schemes: Scheme[],
    selectedLanguage: Language,
    systemLanguage: Language,
    iconLabels: IconLabels,
    focusedOccurrenceKey: string | null,
    sortAscending: boolean = true,
    hasLoadedChildren: (id: string) => boolean = () => false,
): TreeNode[] {
    function buildOccurrenceKey(schemeId: string, pathIds: string[]) {
        return `${schemeId}::${pathIds.join(">")}`;
    }

    function buildNode(
        item: Concept | Scheme,
        childNodes: TreeNode[],
        schemeId: string,
        pathIds: string[],
    ): TreeNode {
        const key =
            "top_concepts" in item
                ? item.id
                : buildOccurrenceKey(schemeId, pathIds);

        const concept = item as Concept;
        // leaf=false tells OpenVue Tree the node has children that haven't
        // been loaded yet. For schemes and fully-loaded concepts use undefined
        // (OpenVue defaults to checking children array length).
        let leaf: boolean | undefined;
        if (!("top_concepts" in item)) {
            if (concept.has_narrower && !hasLoadedChildren(concept.id)) {
                leaf = false;
            } else if (!concept.has_narrower && !concept.narrower?.length) {
                leaf = true;
            }
        }

        return {
            key,
            label: getItemLabel(
                item,
                selectedLanguage.code,
                systemLanguage.code,
            ).value,
            children: childNodes,
            data: {
                ...item,
                schemeId,
            },
            icon: getItemIcon(item),
            iconLabel: getIconLabel(item, iconLabels),
            ...(leaf !== undefined ? { leaf } : {}),
        };
    }

    // When traversing the tree, notice whether the node is focused, and if so,
    // memoize/instruct that the parent should hide its siblings.
    function processItem(
        item: Concept | Scheme,
        children: Concept[],
        schemeId: string,
        pathIds: string[],
    ): NodeAndParentInstruction {
        const sortedChildren = sortItemsByLabel(
            children,
            selectedLanguage.code,
            systemLanguage.code,
            sortAscending,
            NEW,
        );

        // A concept that appears in its own ancestor path would recurse
        // forever. SKOS lets concepts declare each other a parent, and the
        // store hands out one shared object per concept, so such a pair forms
        // a genuine cycle in `narrower`.
        const nonCyclicChildren = sortedChildren.filter(
            (child) => !pathIds.includes(child.id),
        );

        const nodesAndInstructions = nonCyclicChildren.map((child) =>
            processItem(child, child.narrower, schemeId, [
                ...pathIds,
                child.id,
            ]),
        );

        const parentOfFocusedNode = nodesAndInstructions.find(
            (obj) => obj.shouldHideSiblings,
        );

        const childrenAsNodes = parentOfFocusedNode
            ? [parentOfFocusedNode.node]
            : nodesAndInstructions.map((obj) => obj.node);

        const node: TreeNode = buildNode(
            item,
            childrenAsNodes,
            schemeId,
            pathIds,
        );

        let shouldHideSiblings = !!parentOfFocusedNode;

        if (!shouldHideSiblings && focusedOccurrenceKey) {
            const focalChild = (node.children ?? []).find(
                (childNode: TreeNode) => childNode.key === focusedOccurrenceKey,
            );
            if (focalChild) {
                node.children = [focalChild];
                shouldHideSiblings = true;
            }
        }

        return { node, shouldHideSiblings };
    }

    const focalScheme = schemes.find(
        (schemeItem) => schemeItem.id === focusedOccurrenceKey,
    );
    if (focalScheme) {
        return [
            processItem(
                focalScheme,
                focalScheme.top_concepts,
                focalScheme.id,
                [],
            ).node,
        ];
    }

    const sortedSchemes = sortItemsByLabel(
        schemes,
        selectedLanguage.code,
        systemLanguage.code,
        sortAscending,
    );

    const reshapedSchemes = [];
    for (const scheme of sortedSchemes) {
        const { node, shouldHideSiblings } = processItem(
            scheme,
            scheme.top_concepts,
            scheme.id,
            [],
        );
        if (shouldHideSiblings) {
            return [node];
        } else {
            reshapedSchemes.push(node);
        }
    }

    return reshapedSchemes;
}

export function checkDeepEquality(value1: unknown, value2: unknown): boolean {
    if (typeof value1 !== typeof value2) {
        return false;
    }

    if (Array.isArray(value1) && Array.isArray(value2)) {
        return (
            value1.length === value2.length &&
            value1.every((item, index) =>
                checkDeepEquality(item, value2[index]),
            )
        );
    }

    if (
        typeof value1 !== "object" ||
        value1 === null ||
        typeof value2 !== "object" ||
        value2 === null
    ) {
        return value1 === value2;
    }

    const object1 = value1 as Record<string, unknown>;
    const object2 = value2 as Record<string, unknown>;

    return Object.keys(object1).every((key) => {
        return checkDeepEquality(object1[key], object2[key]);
    });
}

export function getParentLabels(
    item: SearchResultItem,
    preferredLanguageCode: string,
    systemLanguageCode: string,
): string {
    const arrowIcon = " → ";

    if (!item.parents || item.parents.length === 0) {
        return "";
    }

    return item.parents[0].reduce((acc, parent, index) => {
        const label = getItemLabel(
            parent,
            preferredLanguageCode,
            systemLanguageCode,
        ).value;
        if (label) {
            return acc + (index > 0 ? arrowIcon : "") + label;
        }
        return acc;
    }, "");
}

export function extractDescriptors(
    resource: ResourceInstanceResult | undefined,
    selectedLanguage: Language,
): ResourceDescriptor {
    const descriptors = resource?.descriptors;
    const schemeDescriptor: ResourceDescriptor = {
        name: "",
        description: "",
        language: "",
    };
    if (descriptors) {
        const languagecode = descriptors[selectedLanguage.code]
            ? selectedLanguage.code
            : Object.keys(descriptors)[0];
        const descriptor =
            descriptors[selectedLanguage.code] ?? Object.values(descriptors)[0];
        if (descriptor) {
            schemeDescriptor.name = descriptor.name ?? "";
            schemeDescriptor.description = descriptor.description ?? "";
            schemeDescriptor.language = languagecode;
        }
    }
    return schemeDescriptor;
}

export function getAutonym(code: string, fallback: string): string {
    try {
        const name = new Intl.DisplayNames([code], { type: "language" }).of(
            code,
        );
        if (name) {
            return name;
        }
    } catch {
        // Intl.DisplayNames may not support every code — fall through.
    }
    return fallback;
}

/**
 * Finds the option for a language code: exact match, then case-insensitive,
 * then the base subtag (`en-gb` -> `en`). Returns undefined rather than a
 * different language when none of those match.
 */
export function resolveLanguageOption<Option extends { code: string }>(
    code: string | null | undefined,
    options: Option[],
): Option | undefined {
    if (!code) {
        return undefined;
    }
    const lowerCaseCode = code.toLowerCase();
    const baseSubtag = lowerCaseCode.split("-")[0];
    return (
        options.find((option) => option.code === code) ??
        options.find((option) => option.code.toLowerCase() === lowerCaseCode) ??
        options.find((option) => option.code.toLowerCase() === baseSubtag)
    );
}

export function buildLanguageAliasedNodeData(
    languageCode: ExternalDomainOptionId | null,
    languages: Language[],
): ExternalDomainAliasedNodeData {
    return buildExternalDomainAliasedNodeData(
        languageCode,
        languages.map((language) => ({
            id: language.code,
            text: language.name,
        })),
    );
}

export function getStatementText(
    statements: SchemeStatement[],
    preferredLanguageCode: string,
    systemLanguageCode: string,
): string {
    if (!statements.length) return "";

    function rankLanguage(lang?: string): number {
        if (lang === preferredLanguageCode) return 2;
        if (lang === systemLanguageCode) return 1;
        return 0;
    }

    const best = statements.reduce((bestMatch, current) => {
        const currentLang =
            current.aliased_data?.statement_language?.display_value?.toLowerCase();
        const bestLang =
            bestMatch.aliased_data?.statement_language?.display_value?.toLowerCase();
        if (rankLanguage(currentLang) > rankLanguage(bestLang)) {
            return current;
        }
        return bestMatch;
    });

    return best.aliased_data?.statement_content?.display_value ?? "";
}

export async function createOrUpdateConcept(
    formData: Record<string, unknown>,
    graphSlug: string,
    nodegroupAlias: string,
    scheme: string,
    parent: string,
    router: Router,
    resourceInstanceId?: string,
    tileId?: string,
): Promise<string> {
    if (!resourceInstanceId) {
        const blankConceptTypeTile = (await fetchTileData(
            graphSlug,
            CONCEPT_TYPE_NODE_ALIAS,
        )) as unknown as ConceptType;

        const isTop = scheme === parent;

        const aliased_data: Record<string, unknown> = {
            [nodegroupAlias]: [{ aliased_data: formData }],
            part_of_scheme: {
                aliased_data: { part_of_scheme: scheme },
            },
            type: { aliased_data: blankConceptTypeTile.aliased_data },
        };

        if (isTop) {
            aliased_data.top_concept_of = {
                aliased_data: { top_concept_of: parent },
            };
        } else {
            aliased_data.classification_status = [
                {
                    aliased_data: {
                        classification_status_ascribed_classification: parent,
                    },
                },
            ];
        }

        const concept = await createLingoResource(
            { aliased_data } as ConceptInstance,
            graphSlug,
        );

        await router.push({
            name: graphSlug,
            params: { id: concept.resourceinstanceid },
        });

        return concept.aliased_data[nodegroupAlias][0].tileid;
    } else {
        const tile = await upsertLingoTile(graphSlug, nodegroupAlias, {
            resourceinstance: resourceInstanceId,
            aliased_data: { ...formData },
            tileid: tileId!,
        });

        return tile.tileid;
    }
}

export function getIconLabel(
    item: Concept | Scheme,
    iconLabels: IconLabels,
): string {
    if (dataIsScheme(item)) {
        return iconLabels.scheme;
    }

    if ((item as Concept).guide_term) {
        return iconLabels.guideTerm;
    }

    if ((item as Concept).top_concept) {
        return iconLabels.topConcept;
    }

    return iconLabels.concept;
}

// Advanced Search helpers

let nextConditionId = Date.now();

/**
 * Generate a unique ID for search conditions and groups.
 * Shared between AdvancedSearch page and FacetGroup component.
 */
export function generateConditionId(): string {
    return `cond-${nextConditionId++}`;
}

export function triggerBlobDownload(blob: Blob, filename: string) {
    const url = window.URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = filename;
    link.click();
    window.URL.revokeObjectURL(url);
}

// Mirrors DereferenceableResourceView._may_dereference: anonymous users may
// only fetch RDF for resources in a publicly dereferenceable state.
export function canUserDereferenceResource(
    isAnonymous: boolean,
    lifecycleStateId: string | undefined,
): boolean {
    if (!isAnonymous) {
        return true;
    }

    if (!lifecycleStateId) {
        return false;
    }

    return PUBLICLY_DEREFERENCEABLE_LIFECYCLE_STATE_IDS.includes(
        lifecycleStateId,
    );
}

export function filterTreeByLifecycleStates(
    treeNodes: TreeNode[],
    selectedStateIds: Set<string>,
): TreeNode[] {
    if (selectedStateIds.size === 0) {
        return treeNodes;
    }

    return treeNodes.reduce((visibleNodes: TreeNode[], node: TreeNode) => {
        const filteredChildren = filterTreeByLifecycleStates(
            (node.children ?? []) as TreeNode[],
            selectedStateIds,
        );

        const nodeData = node.data as Concept | Scheme;
        const nodeMatchesFilter =
            nodeData.resource_instance_lifecycle_state_id !== undefined &&
            selectedStateIds.has(nodeData.resource_instance_lifecycle_state_id);

        if (nodeMatchesFilter || filteredChildren.length > 0) {
            visibleNodes.push({ ...node, children: filteredChildren });
        }

        return visibleNodes;
    }, []);
}

const FOCUSABLE_SELECTOR = [
    "a[href]",
    "button:not([disabled])",
    "input:not([disabled])",
    "select:not([disabled])",
    "textarea:not([disabled])",
    '[tabindex]:not([tabindex="-1"])',
].join(", ");

// OpenVue Popover focuses only an [autofocus] element on show, so content
// that can't carry one is otherwise unreachable from the keyboard (2.4.3).
export function focusFirstFocusableElement(container: HTMLElement | null) {
    container?.querySelector<HTMLElement>(FOCUSABLE_SELECTOR)?.focus();
}

/**
 * Call after removing an item from a rendered list, with the list as it is
 * now. The removed row's button had focus, so without this focus drops to
 * <body> (2.4.3). Once the list has re-rendered, this focuses the item that
 * took the removed one's place (or the one before it, if the last was
 * removed), or calls `focusWhenEmpty` when nothing is left.
 */
export async function focusNeighborAfterRemoval<Item>({
    remainingItems,
    removedIndex,
    focusItem,
    focusWhenEmpty,
}: {
    remainingItems: Item[];
    removedIndex: number;
    focusItem: (item: Item) => void;
    focusWhenEmpty: () => void;
}) {
    const itemToFocus =
        remainingItems[removedIndex] ?? remainingItems[removedIndex - 1];
    await nextTick();
    if (itemToFocus) {
        focusItem(itemToFocus);
    } else {
        focusWhenEmpty();
    }
}

type SplitterLayout = "horizontal" | "vertical";

/**
 * OpenVue puts role="separator" on the Splitter gutter, which isn't
 * focusable, and leaves the handle inside it, which is, with no role or name
 * (4.1.2). This moves the separator semantics onto the handle. Pass-through
 * attributes bind after OpenVue's own, so these win.
 *
 * OpenVue's aria-valuenow is always the size of the first panel, so
 * `primaryPanelId` (aria-controls) must be the first panel too. `isVisible`
 * hides the gutter while one of the two panels is hidden.
 */
export function getSplitterGutterPassThrough({
    label,
    primaryPanelId,
    layout = "horizontal",
    isVisible = true,
}: {
    label: string;
    primaryPanelId: string;
    layout?: SplitterLayout;
    isVisible?: boolean;
}) {
    return {
        gutter: {
            role: "none",
            style: { display: isVisible ? "flex" : "none" },
        },
        gutterHandle: {
            role: "separator",
            "aria-label": label,
            "aria-controls": primaryPanelId,
            "aria-valuemin": 0,
            "aria-valuemax": 100,
            // OpenVue passes `layout` through, but the line between
            // side-by-side (horizontal layout) panels is vertical.
            "aria-orientation":
                layout === "horizontal" ? "vertical" : "horizontal",
        },
    };
}

// Non-focusable targets get tabindex="-1", which keeps them out of the tab order.
export function focusWithoutScrolling(element: HTMLElement) {
    if (element.tabIndex < 0 && !element.hasAttribute("tabindex")) {
        element.setAttribute("tabindex", "-1");
    }
    element.focus({ preventScroll: true });
}

export function focusFirstElementById(...elementIds: string[]) {
    for (const elementId of elementIds) {
        const element = document.getElementById(elementId);
        if (element) {
            focusWithoutScrolling(element);
            return;
        }
    }
}

const DEFAULT_ROOT_FONT_SIZE_IN_PIXELS = 16;

// Scales a px size written for the 16px default to the user's root font size.
export function scaleWithRootFontSize(pixelsAtDefaultFontSize: number) {
    const rootFontSize = parseFloat(
        getComputedStyle(document.documentElement).fontSize,
    );
    return Math.round(
        (pixelsAtDefaultFontSize * rootFontSize) /
            DEFAULT_ROOT_FONT_SIZE_IN_PIXELS,
    );
}

export function escapeRegExp(text: string) {
    return text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

/**
 * Split a label into the parts that match the tree filter (case-insensitive)
 * and the parts that don't, so matches can be highlighted. The filter is
 * user text and is matched literally.
 */
export function splitLabelForFilterHighlight(
    label: string,
    filter?: string,
): { text: string; highlight: boolean }[] {
    if (!filter) {
        return [{ text: label, highlight: false }];
    }

    const filterPattern = new RegExp(`(${escapeRegExp(filter)})`, "gi");
    const lowercaseFilter = filter.toLowerCase();

    return label
        .split(filterPattern)
        .filter((part) => part !== "")
        .map((part) => ({
            text: part,
            highlight: part.toLowerCase() === lowercaseFilter,
        }));
}

function hasUrlUnsafeCharacter(text: string) {
    return [...text].some((character) => {
        const characterCode = character.charCodeAt(0);
        return (
            characterCode <= 0x20 ||
            characterCode === 0x7f ||
            /\s/.test(character)
        );
    });
}

function isProtocolRelative(path: string) {
    return /^\/[/\\]/.test(path);
}

/**
 * Return `value` if it is a same-origin path that is safe to redirect to
 * after sign-in (for example "/concept/123?scheme=1"), otherwise undefined.
 * Rejects absolute URLs, protocol-relative "//host" and "/\\host" forms, and
 * anything containing whitespace or control characters. The result is the
 * path as the browser parses it, so it cannot resolve to another origin.
 */
export function getSafeNextPath(value: unknown): string | undefined {
    const candidate = Array.isArray(value) ? value[0] : value;
    if (typeof candidate !== "string") {
        return undefined;
    }
    if (
        !candidate.startsWith("/") ||
        isProtocolRelative(candidate) ||
        hasUrlUnsafeCharacter(candidate)
    ) {
        return undefined;
    }

    let parsedUrl: URL;
    try {
        parsedUrl = new URL(candidate, window.location.origin);
    } catch {
        return undefined;
    }
    if (
        parsedUrl.origin !== window.location.origin ||
        isProtocolRelative(parsedUrl.pathname)
    ) {
        return undefined;
    }
    return `${parsedUrl.pathname}${parsedUrl.search}${parsedUrl.hash}`;
}

export const CONCEPT_ROUTE_NAMES: ReadonlySet<string> = new Set([
    routeNames.concept,
    routeNames.conceptByIdentifier,
]);

export const SCHEME_ROUTE_NAMES: ReadonlySet<string> = new Set([
    routeNames.scheme,
    routeNames.schemeByIdentifier,
]);

/**
 * Map scheme/concept URI to the current resource ID, if available.
 */
export function getCurrentResourceId(
    route: Pick<RouteLocationNormalizedLoaded, "name" | "meta" | "params">,
): string | undefined {
    const routeName = String(route.name ?? "");
    if (
        !CONCEPT_ROUTE_NAMES.has(routeName) &&
        !SCHEME_ROUTE_NAMES.has(routeName)
    ) {
        return undefined;
    }
    const resolvedResourceId = route.meta.resolvedResourceId as
        | string
        | undefined;
    const idParam = route.params.id as string | undefined;
    return resolvedResourceId || idParam || undefined;
}

export function isConceptRoute(
    route: Pick<RouteLocationNormalizedLoaded, "name">,
) {
    return CONCEPT_ROUTE_NAMES.has(String(route.name ?? ""));
}
