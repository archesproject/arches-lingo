<script setup lang="ts">
import {
    computed,
    inject,
    nextTick,
    onMounted,
    provide,
    reactive,
    ref,
    useId,
    useTemplateRef,
    watch,
} from "vue";
import type { Ref } from "vue";
import Button from "openvue/button";

import {
    useRoute,
    useRouter,
    isNavigationFailure,
    NavigationFailureType,
} from "vue-router";
import { useGettext } from "vue3-gettext";
import { storeToRefs } from "pinia";
import Skeleton from "openvue/skeleton";
import InputText from "openvue/inputtext";
import Message from "openvue/message";

import Tree from "openvue/tree";

import TreeRow from "@/arches_lingo/components/tree/components/TreeRow/TreeRow.vue";
import FetchErrorMessage from "@/arches_lingo/components/generic/FetchErrorMessage.vue";

import {
    LOCKED_LIFECYCLE_STATE_ID,
    RETIRED_LIFECYCLE_STATE_ID,
} from "@/arches_lingo/constants.ts";

import { useAnnouncer } from "@/arches_lingo/composables/useAnnouncer.ts";
import { useConceptStore } from "@/arches_lingo/stores/useConceptStore.ts";
import {
    fetchLifecycleStates,
    fetchConceptAncestorPaths,
} from "@/arches_lingo/api.ts";
import { useLanguageStore } from "@/arches_lingo/stores/useLanguageStore.ts";

import {
    getCurrentResourceId,
    getDisplayedLifecycleStateName,
    treeFromSchemes,
    navigateToSchemeOrConcept,
    filterTreeByLifecycleStates,
} from "@/arches_lingo/utils.ts";

import { useCappedTreeFilter } from "@/arches_lingo/components/tree/utils/capped-filter.ts";
import { useTreeKeyboardNavigation } from "@/arches_lingo/components/tree/utils/tree-keyboard-navigation.ts";
import LifecycleStateFilter from "@/arches_lingo/components/tree/components/LifecycleStateFilter.vue";
import { useFetchState } from "@/arches_lingo/composables/useFetchState.ts";

import type {
    TreePassThroughMethodOptions,
    TreeExpandedKeys,
    TreeSelectionKeys,
} from "openvue/tree";
import type { TreeNode } from "openvue/treenode";
import type {
    IconLabels,
    LifecycleState,
    Scheme,
    Concept,
    ResourceInstanceLifecycleState,
} from "@/arches_lingo/types";

const props = withDefaults(
    defineProps<{
        isOpen?: boolean;
    }>(),
    {
        isOpen: true,
    },
);

const resourceInstanceLifecycleStates = inject<
    Ref<ResourceInstanceLifecycleState[] | undefined>
>("resourceInstanceLifecycleStates");

const { $gettext } = useGettext();
const route = useRoute();
const router = useRouter();

const NEW = "new";
const FOCUS = computed(() => $gettext("Focus"));
const UNFOCUS = computed(() => $gettext("Unfocus"));
const ADD_CHILD = computed(() => $gettext("Add child"));
const DELETE = computed(() => $gettext("Delete"));
const EXPORT = computed(() => $gettext("Export"));
const PRESS_TAB_FOR_ACTIONS = computed(() => $gettext("Press Tab for actions"));

const FILTER_CONCEPTS = computed(() => $gettext("Filter concepts"));
const FILTER_CAPPED_MESSAGE = computed(() =>
    $gettext("Please refine your query."),
);
const SORTED_ASCENDING = computed(() => $gettext("Sorted A to Z"));
const SORTED_DESCENDING = computed(() => $gettext("Sorted Z to A"));
const CONCEPT_HIERARCHY = computed(() => $gettext("Concept hierarchy"));

const iconLabels = computed<IconLabels>(() =>
    Object.freeze({
        concept: $gettext("Concept"),
        guideTerm: $gettext("Guide Term"),
        scheme: $gettext("Scheme"),
        topConcept: $gettext("Top Concept"),
    }),
);

const schemes = ref<Scheme[]>([]);
const shouldSortByAscending = ref(route.query.sort !== "desc");
const focusedNode = ref<TreeNode | null>(null);
const focusedOccurrenceKey = ref<string | null>(null);
const activeTreeItemKey = ref<string | null>(null);
const treeActionsHintId = useId();
const filterToolbar = useTemplateRef<HTMLElement>("filterToolbar");
const { onTreeKeydown } = useTreeKeyboardNavigation(filterFromTreeTypeahead);
const { announce } = useAnnouncer();

const selectedKeys = ref<TreeSelectionKeys>({});
const lastNonEmptySelectedKeys = ref<TreeSelectionKeys>({});
const expandedKeys = ref<TreeExpandedKeys>({});
const filterValue = ref((route.query.filter as string) ?? "");
const lifecycleStates = ref<LifecycleState[]>([]);
const selectedLifecycleStateIds = ref<string[]>(getInitialLifecycleStateIds());

const FILTER_RENDER_CAP = 2500;
const FILTER_DEBOUNCE_MS = 500;
const SKELETON_ROW_COUNT = 14;

const suppressScrollOnNextRouteSelect = ref(false);
const hasCompletedInitialLoad = ref(false);

interface TreeFetchFailure {
    // Identifies the fetch, so a later success of the same fetch clears it.
    fetchKey: string;
    summary: string;
    error: unknown;
    retry: () => Promise<void>;
}

const conceptsFetchError = ref<unknown>();
const {
    fetchError: lifecycleStatesFetchError,
    trackFetch: trackLifecycleStatesFetch,
} = useFetchState();
// The latest failed child or ancestor-path fetch. Shown above the tree rather
// than inside the failed row, so the Retry button stays out of the tree's
// roving keyboard navigation.
const treeFetchFailure = ref<TreeFetchFailure | null>(null);

const conceptStore = useConceptStore();
const { selectedLanguage, systemLanguage } = storeToRefs(useLanguageStore());

onMounted(async () => {
    const hasFetchedConcepts = await fetchConcepts();
    await fetchTreeLifecycleStates();
    if (hasFetchedConcepts) {
        await showFetchedConcepts();
    }
});

async function fetchConcepts(): Promise<boolean> {
    conceptsFetchError.value = undefined;
    try {
        await conceptStore.initialize();
        return true;
    } catch (error) {
        conceptsFetchError.value = error;
        return false;
    }
}

async function retryFetchingConcepts() {
    if (await fetchConcepts()) {
        await showFetchedConcepts();
    }
}

async function fetchTreeLifecycleStates() {
    await trackLifecycleStatesFetch(async () => {
        lifecycleStates.value = await fetchLifecycleStates();

        if (!route.query.lifecycle) {
            selectedLifecycleStateIds.value = lifecycleStates.value.map(
                (state) => state.id,
            );
        }
    });
}

async function showFetchedConcepts() {
    const priorSortedSchemeIds = tree.value.map((treeNode) => treeNode.key);

    schemes.value = [...conceptStore.schemes].sort((schemeA, schemeB) => {
        return (
            priorSortedSchemeIds.indexOf(schemeA.id) -
            priorSortedSchemeIds.indexOf(schemeB.id)
        );
    });

    await nextTick();
    await selectNodeFromRoute(route, false);

    if (props.isOpen) {
        await handleTreeOpened();
    }

    hasCompletedInitialLoad.value = true;
}

const resourceInstanceLifecycleStateCanEditById = computed(() =>
    Object.fromEntries(
        (resourceInstanceLifecycleStates?.value ?? []).map(
            (
                resourceInstanceLifecycleState: ResourceInstanceLifecycleState,
            ) => [
                resourceInstanceLifecycleState.id,
                resourceInstanceLifecycleState.can_edit_resource_instances ===
                    true,
            ],
        ),
    ),
);

const resourceInstanceLifecycleStateIsRetiredById = computed(() =>
    Object.fromEntries(
        (resourceInstanceLifecycleStates?.value ?? []).map(
            (state: ResourceInstanceLifecycleState) => [
                state.id,
                state.id === RETIRED_LIFECYCLE_STATE_ID,
            ],
        ),
    ),
);

provide(
    "resourceInstanceLifecycleStateCanEditById",
    resourceInstanceLifecycleStateCanEditById,
);

provide(
    "resourceInstanceLifecycleStateIsRetiredById",
    resourceInstanceLifecycleStateIsRetiredById,
);

const lockedSchemeIds = computed(
    () =>
        new Set(
            schemes.value
                .filter(
                    (s) =>
                        s.resource_instance_lifecycle_state_id ===
                        LOCKED_LIFECYCLE_STATE_ID,
                )
                .map((s) => s.id),
        ),
);
provide("lockedSchemeIds", lockedSchemeIds);

const loadingNodeKeys = reactive(new Set<string>());
provide("loadingNodeKeys", loadingNodeKeys);

const sortIcon = computed(() => {
    const direction = shouldSortByAscending.value ? "down" : "up";
    return `pi pi-sort-alpha-${direction}`;
});

const tree = computed(() => {
    return treeFromSchemes(
        schemes.value,
        selectedLanguage.value,
        systemLanguage.value,
        iconLabels.value,
        focusedOccurrenceKey.value,
        shouldSortByAscending.value,
        conceptStore.hasLoadedChildren,
    );
});

const lifecycleStateFilteredTree = computed(() => {
    const ids = selectedLifecycleStateIds.value;
    const total = lifecycleStates.value.length;

    if (total === 0 || ids.length >= total) {
        return tree.value;
    }
    if (ids.length === 0) {
        return [];
    }
    return filterTreeByLifecycleStates(tree.value, new Set(ids));
});

const { debouncedFilterValue, filteredTree, isFilterCapped } =
    useCappedTreeFilter(
        lifecycleStateFilteredTree,
        expandedKeys,
        filterValue,
        FILTER_DEBOUNCE_MS,
        FILTER_RENDER_CAP,
        getSearchableText,
    );

const displayTree = computed<TreeNode[]>(() => {
    const parentKeyToNewChild = new Map<string, TreeNode>();
    const sourceQueue = [...tree.value];

    for (const currentSourceNode of sourceQueue) {
        const sourceChildren = (currentSourceNode.children ?? []) as TreeNode[];

        const sourceNewChild = sourceChildren.find(
            (childNode) => childNode.data.id === NEW,
        );

        if (sourceNewChild) {
            parentKeyToNewChild.set(currentSourceNode.key, sourceNewChild);
        }

        sourceQueue.push(...sourceChildren);
    }

    const filteredQueue = [...filteredTree.value];

    for (const currentFilteredNode of filteredQueue) {
        const newChildFromSource = parentKeyToNewChild.get(
            currentFilteredNode.key,
        );

        if (newChildFromSource) {
            const currentChildren = (currentFilteredNode.children ??
                []) as TreeNode[];
            const alreadyHasNew = currentChildren.some(
                (childNode) => childNode.data.id === NEW,
            );

            if (!alreadyHasNew) {
                currentFilteredNode.children = [
                    newChildFromSource,
                    ...currentChildren,
                ];
            }
        }

        filteredQueue.push(
            ...((currentFilteredNode.children ?? []) as TreeNode[]),
        );
    }

    return filteredTree.value;
});

watch(
    () => route.path,
    async () => {
        const shouldScroll = !suppressScrollOnNextRouteSelect.value;
        suppressScrollOnNextRouteSelect.value = false;

        await selectNodeFromRoute(route, shouldScroll);
    },
);

watch([() => route.query.scheme, () => route.query.parent], async () => {
    if (route.params.id !== NEW) return;
    await selectNodeFromRoute(route, true);
});

watch(debouncedFilterValue, (currentFilter) => {
    router.replace({
        query: { ...route.query, filter: currentFilter || undefined },
    });
});

watch(shouldSortByAscending, (isAscending) => {
    router.replace({
        query: { ...route.query, sort: isAscending ? undefined : "desc" },
    });
});

watch(
    () => route.query.filter,
    (queryFilter) => {
        filterValue.value = (queryFilter as string) ?? "";
    },
);

watch(
    () => route.query.sort,
    (querySort) => {
        shouldSortByAscending.value = querySort !== "desc";
    },
);

watch(selectedLifecycleStateIds, (ids) => {
    const total = lifecycleStates.value.length;
    let lifecycleParam: string | undefined;

    if (ids.length === 0) {
        lifecycleParam = "none";
    } else if (ids.length >= total && total > 0) {
        lifecycleParam = undefined;
    } else {
        lifecycleParam = ids.join(",");
    }

    router.replace({
        query: { ...route.query, lifecycle: lifecycleParam },
    });
});

watch(
    () => route.query.lifecycle,
    (queryLifecycle) => {
        let newIds: string[];

        if (queryLifecycle === "none") {
            newIds = [];
        } else if (queryLifecycle) {
            newIds = (queryLifecycle as string).split(",");
        } else {
            newIds = lifecycleStates.value.map(
                (lifecycleState) => lifecycleState.id,
            );
        }

        if (newIds.join(",") === selectedLifecycleStateIds.value.join(",")) {
            return;
        }

        selectedLifecycleStateIds.value = newIds;
    },
);

watch(
    () => props.isOpen,
    async (nextIsOpen) => {
        if (!nextIsOpen) {
            return;
        }

        await handleTreeOpened();
    },
);

watch(
    selectedKeys,
    (nextSelectedKeys) => {
        if (Object.keys(nextSelectedKeys).length) {
            lastNonEmptySelectedKeys.value = nextSelectedKeys;
            return;
        }

        if (Object.keys(lastNonEmptySelectedKeys.value).length) {
            selectedKeys.value = lastNonEmptySelectedKeys.value;
        }
    },
    { deep: true },
);

watch(focusedNode, async (nextFocusedNode, previousFocusedNode) => {
    if (!props.isOpen) {
        return;
    }

    if (!previousFocusedNode && nextFocusedNode) {
        focusedOccurrenceKey.value = nextFocusedNode.key;

        await nextTick();
        scrollToOccurrenceKeyInTree(nextFocusedNode.key, false);
        await ensureFilterParentsExpanded();
        return;
    }

    if (previousFocusedNode && !nextFocusedNode) {
        const priorOccurrenceKey = previousFocusedNode.key;

        focusedOccurrenceKey.value = null;

        await nextTick();
        scrollToOccurrenceKeyInTree(priorOccurrenceKey, true);
        await ensureFilterParentsExpanded();
    }
});

watch(
    debouncedFilterValue,
    async (nextDebouncedFilterValue, previousDebouncedFilterValue) => {
        if (previousDebouncedFilterValue && !nextDebouncedFilterValue) {
            if (!props.isOpen) {
                return;
            }

            await nextTick();
            const currentResourceId = getCurrentResourceId(route);
            if (currentResourceId) {
                scrollToItemInTree(currentResourceId, true);
            }
            return;
        }

        if (!nextDebouncedFilterValue) {
            return;
        }

        await nextTick();
        expandVisibleParentsWithNewChild(displayTree.value);
    },
    { flush: "post" },
);

function getInitialLifecycleStateIds(): string[] {
    if (route.query.lifecycle === "none") {
        return [];
    }
    if (route.query.lifecycle) {
        return (route.query.lifecycle as string).split(",");
    }
    return [];
}

function getSearchableText(treeNode: TreeNode) {
    const nodeData = treeNode.data as unknown as Scheme | Concept;

    const nodeLabelText = (treeNode.label ?? "").toString();
    const labelValuesFromData = (nodeData.labels ?? [])
        .map((labelItem) => (labelItem?.value ?? "").toString())
        .join(" ");

    return `${nodeLabelText} ${labelValuesFromData}`.toLowerCase();
}

function setExpandedKeysToOnly(theseExpandedKeys: Set<string>) {
    expandedKeys.value = Object.fromEntries(
        [...theseExpandedKeys].map((expandedKey) => [expandedKey, true]),
    ) as TreeExpandedKeys;
}

function mergeExpandedKeys(keysToAdd: Set<string>) {
    expandedKeys.value = {
        ...expandedKeys.value,
        ...Object.fromEntries([...keysToAdd].map((key) => [key, true])),
    } as TreeExpandedKeys;
}

function findAllNewOccurrencesInTree() {
    const foundOccurrences: Array<{
        occurrenceKey: string;
        pathKeys: string[];
    }> = [];

    const matchQueue = tree.value.map((rootTreeNode) => ({
        treeNode: rootTreeNode,
        path: [rootTreeNode],
    }));

    for (const matchItem of matchQueue) {
        const currentTreeNode = matchItem.treeNode;
        const currentPath = matchItem.path;

        if (currentTreeNode.data.id === NEW) {
            const pathKeys = currentPath.map((pathNode) => pathNode.key);
            const parentPathKeys = pathKeys.slice(
                0,
                Math.max(0, pathKeys.length - 1),
            );

            foundOccurrences.push({
                occurrenceKey: currentTreeNode.key,
                pathKeys: parentPathKeys,
            });
        }

        const children = (currentTreeNode.children ?? []) as TreeNode[];
        matchQueue.push(
            ...children.map((childNode) => ({
                treeNode: childNode,
                path: [...currentPath, childNode],
            })),
        );
    }

    return foundOccurrences;
}

function scrollOccurrenceIntoView(occurrenceKey: string) {
    nextTick(() => {
        document
            .getElementById(`tree-node-${occurrenceKey}`)
            ?.scrollIntoView({ behavior: "smooth", block: "center" });
    });
}

function expandAndSelectOccurrences(
    newOccurrences: Array<{ occurrenceKey: string; pathKeys: string[] }>,
) {
    const keysToExpand = new Set<string>();

    for (const occurrenceItem of newOccurrences) {
        for (const pathKey of occurrenceItem.pathKeys) {
            keysToExpand.add(pathKey);
        }
        keysToExpand.add(occurrenceItem.occurrenceKey);
    }

    setExpandedKeysToOnly(keysToExpand);
    selectedKeys.value = { [newOccurrences[0].occurrenceKey]: true };
}

function expandVisibleParentsWithNewChild(treeNodes: TreeNode[]) {
    const keysToExpand = new Set<string>();
    const queue = [...treeNodes];

    for (const currentNode of queue) {
        const children = currentNode.children ?? [];

        if (children.some((childNode) => childNode.data.id === NEW)) {
            keysToExpand.add(currentNode.key);
        }

        queue.push(...children);
    }

    if (!keysToExpand.size) {
        return;
    }

    expandedKeys.value = {
        ...expandedKeys.value,
        ...Object.fromEntries(
            [...keysToExpand].map((keyItem) => [keyItem, true]),
        ),
    };
}

async function ensureFilterParentsExpanded() {
    if (!debouncedFilterValue.value) {
        return;
    }

    await nextTick();
    expandVisibleParentsWithNewChild(displayTree.value);
}

async function handleTreeOpened() {
    await nextTick();

    const newOccurrences = findAllNewOccurrencesInTree();

    if (newOccurrences.length) {
        expandAndSelectOccurrences(newOccurrences);
        await nextTick();
        scrollOccurrenceIntoView(newOccurrences[0].occurrenceKey);
        return;
    }

    const currentResourceId = getCurrentResourceId(route);
    if (currentResourceId) {
        scrollToItemInTree(currentResourceId, true);
    }
}

function scrollToOccurrenceKeyInTree(
    occurrenceKey: string,
    shouldScroll: boolean,
) {
    const matchQueue = tree.value.map((rootTreeNode) => ({
        treeNode: rootTreeNode,
        path: [rootTreeNode],
    }));

    for (const matchItem of matchQueue) {
        const currentTreeNode = matchItem.treeNode;
        const currentPath = matchItem.path;

        if (currentTreeNode.key === occurrenceKey) {
            const keysToExpand = new Set<string>();

            for (const ancestorNode of currentPath.slice(0, -1)) {
                keysToExpand.add(ancestorNode.key);
            }

            mergeExpandedKeys(keysToExpand);

            selectedKeys.value = { [occurrenceKey]: true };

            if (shouldScroll) {
                scrollOccurrenceIntoView(occurrenceKey);
            }

            return;
        }

        const children = currentTreeNode.children ?? [];
        matchQueue.push(
            ...children.map((childNode) => ({
                treeNode: childNode,
                path: [...currentPath, childNode],
            })),
        );
    }
}

function removeAllNewNodes() {
    for (const schemeItem of schemes.value) {
        schemeItem.top_concepts = (schemeItem.top_concepts ?? []).filter(
            (conceptItem) => conceptItem.id !== NEW,
        );

        const traversalQueue = [...(schemeItem.top_concepts ?? [])];
        const visitedConceptObjects = new Set<Concept>();

        for (const currentConcept of traversalQueue) {
            if (visitedConceptObjects.has(currentConcept)) {
                continue;
            }
            visitedConceptObjects.add(currentConcept);

            currentConcept.narrower = (currentConcept.narrower ?? []).filter(
                (childConcept) => childConcept.id !== NEW,
            );

            traversalQueue.push(...(currentConcept.narrower ?? []));
        }
    }
}

function addNewConceptToTree(schemeId: string, parentId: string) {
    const targetScheme = schemes.value.find(
        (schemeItem) => schemeItem.id === schemeId,
    );

    if (!targetScheme) {
        return;
    }

    const newConcept: Concept = {
        id: NEW,
        labels: [
            {
                language_id: selectedLanguage.value.code,
                value: $gettext("New concept"),
                valuetype_id: "preferred label",
            },
        ],
        narrower: [],
    };

    if (schemeId === parentId) {
        targetScheme.top_concepts = targetScheme.top_concepts ?? [];

        const alreadyHasNew = targetScheme.top_concepts.some(
            (conceptItem) => conceptItem.id === NEW,
        );

        if (!alreadyHasNew) {
            targetScheme.top_concepts.unshift(newConcept);
        }

        schemes.value = schemes.value.map((existingScheme) => {
            return existingScheme.id === schemeId
                ? targetScheme
                : existingScheme;
        });

        return;
    }

    const visitedConceptObjects = new Set<Concept>();
    const traversalQueue = [...(targetScheme.top_concepts ?? [])];

    for (const currentConcept of traversalQueue) {
        if (visitedConceptObjects.has(currentConcept)) {
            continue;
        }

        visitedConceptObjects.add(currentConcept);

        if (currentConcept.id === parentId) {
            currentConcept.narrower = currentConcept.narrower ?? [];

            const alreadyHasNew = currentConcept.narrower.some(
                (childConcept) => childConcept.id === NEW,
            );

            if (!alreadyHasNew) {
                currentConcept.narrower.unshift(newConcept);
            }
        }

        traversalQueue.push(...(currentConcept.narrower ?? []));
    }

    schemes.value = schemes.value.map((existingScheme) => {
        return existingScheme.id === schemeId ? targetScheme : existingScheme;
    });
}

function scrollToItemInTree(
    nodeId: string,
    shouldScroll: boolean,
    preferredOccurrenceKey?: string,
) {
    const matchQueue = tree.value.map((rootTreeNode) => ({
        treeNode: rootTreeNode,
        path: [rootTreeNode],
    }));

    const matches: Array<{ treeNode: TreeNode; path: TreeNode[] }> = [];

    for (const matchItem of matchQueue) {
        const currentTreeNode = matchItem.treeNode;
        const currentPath = matchItem.path;

        if (currentTreeNode.data.id === nodeId) {
            matches.push({ treeNode: currentTreeNode, path: currentPath });
        }

        const children = currentTreeNode.children ?? [];
        matchQueue.push(
            ...children.map((childNode) => ({
                treeNode: childNode,
                path: [...currentPath, childNode],
            })),
        );
    }

    if (!matches.length) {
        return false;
    }

    const keysToExpand = new Set<string>();
    for (const matchItem of matches) {
        for (const ancestorNode of matchItem.path.slice(0, -1)) {
            keysToExpand.add(ancestorNode.key);
        }
    }

    if (!debouncedFilterValue.value) {
        mergeExpandedKeys(keysToExpand);
    }

    const matchedKeysInOrder = matches.map(
        (matchItem) => matchItem.treeNode.key,
    );

    const currentSelectedPrimaryKey = Object.keys(selectedKeys.value)[0];
    const preferredIsValid =
        preferredOccurrenceKey &&
        matchedKeysInOrder.includes(preferredOccurrenceKey);

    const retainedIsValid =
        !shouldScroll &&
        currentSelectedPrimaryKey &&
        matchedKeysInOrder.includes(currentSelectedPrimaryKey);

    let primaryOccurrenceKey = matchedKeysInOrder[0];

    if (retainedIsValid) {
        primaryOccurrenceKey = currentSelectedPrimaryKey!;
    }
    if (preferredIsValid) {
        primaryOccurrenceKey = preferredOccurrenceKey!;
    }

    const orderedSelectedKeys = [
        primaryOccurrenceKey,
        ...matchedKeysInOrder.filter(
            (keyItem) => keyItem !== primaryOccurrenceKey,
        ),
    ];

    selectedKeys.value = Object.fromEntries(
        orderedSelectedKeys.map((keyItem) => [keyItem, true]),
    );

    if (!shouldScroll) {
        return true;
    }

    scrollOccurrenceIntoView(primaryOccurrenceKey);
    return true;
}

async function revealConceptInTree(
    conceptId: string,
    shouldScroll: boolean,
    preferredOccurrenceKey?: string,
) {
    if (scrollToItemInTree(conceptId, shouldScroll, preferredOccurrenceKey)) {
        return;
    }

    const revealFetchKey = `reveal:${conceptId}`;
    const retryRevealingConcept = async () => {
        await revealConceptInTree(conceptId, true, preferredOccurrenceKey);
    };

    let paths: Array<{ searchResults: Array<{ id: string }> }>;
    try {
        paths = await fetchConceptAncestorPaths(conceptId);
    } catch (error) {
        showTreeFetchFailure(
            revealFetchKey,
            $gettext("Unable to show this concept in the hierarchy"),
            error,
            retryRevealingConcept,
        );
        return;
    }

    if (!paths?.length || !paths[0].searchResults?.length) return;

    const pathNodes = paths[0].searchResults;
    const schemeId: string = pathNodes[0].id;
    const ancestorsToLoad = pathNodes.slice(1, -1);

    for (const [index, ancestor] of ancestorsToLoad.entries()) {
        if (conceptStore.hasLoadedChildren(ancestor.id)) continue;

        const pathIds = pathNodes.slice(1, index + 2).map((node) => node.id);
        const occurrenceKey = `${schemeId}::${pathIds.join(">")}`;

        loadingNodeKeys.add(occurrenceKey);
        try {
            await conceptStore.loadChildren(ancestor.id);
        } catch (error) {
            showTreeFetchFailure(
                revealFetchKey,
                $gettext("Unable to show this concept in the hierarchy"),
                error,
                retryRevealingConcept,
            );
            return;
        } finally {
            loadingNodeKeys.delete(occurrenceKey);
        }
        await nextTick();
    }

    clearTreeFetchFailure(revealFetchKey);
    scrollToItemInTree(conceptId, shouldScroll, preferredOccurrenceKey);
}

async function selectNodeFromRoute(
    newRoute: typeof route,
    shouldScroll: boolean,
) {
    // Undefined on routes that aren't a concept or scheme (e.g. sources).
    const routeNodeId = getCurrentResourceId(newRoute);

    removeAllNewNodes();

    if (!routeNodeId) return;

    if (routeNodeId === NEW) {
        addNewConceptToTree(
            newRoute.query.scheme as string,
            newRoute.query.parent as string,
        );

        await nextTick();

        if (hasCompletedInitialLoad.value && props.isOpen) {
            await handleTreeOpened();
        }

        await ensureFilterParentsExpanded();
        return;
    }

    const priorSelectedPrimaryKey = Object.keys(selectedKeys.value)[0] ?? null;

    let preferredOccurrenceKey: string | undefined;
    if (!shouldScroll) {
        preferredOccurrenceKey = priorSelectedPrimaryKey ?? undefined;
    }

    await revealConceptInTree(
        routeNodeId,
        shouldScroll,
        preferredOccurrenceKey,
    );

    await ensureFilterParentsExpanded();
}

async function onNodeSelect(node: TreeNode) {
    if (node.data.id === NEW) return;

    const conceptId: string = node.data?.id;
    const isConcept = node.data?.top_concepts === undefined;
    const concept = isConcept ? conceptStore.findConcept(conceptId) : null;
    if (
        concept &&
        !conceptStore.hasLoadedChildren(conceptId) &&
        concept.has_narrower
    ) {
        fetchChildConcepts(node);
    }

    const selectedKeysBeforeNavigation = { ...selectedKeys.value };

    await nextTick();
    scrollToItemInTree(node.data.id, false);

    suppressScrollOnNextRouteSelect.value = true;
    const navigationResult = await navigateToSchemeOrConcept(router, node.data);

    if (!isNavigationFailure(navigationResult)) return;

    suppressScrollOnNextRouteSelect.value = false;

    if (isNavigationFailure(navigationResult, NavigationFailureType.duplicated))
        return;

    selectedKeys.value = selectedKeysBeforeNavigation;
    const primaryOriginalKey = Object.keys(selectedKeysBeforeNavigation)[0];

    if (primaryOriginalKey) {
        scrollOccurrenceIntoView(primaryOriginalKey);
    }
}

function onTreeFocusIn(event: FocusEvent) {
    const treeRootElement = event.currentTarget as HTMLElement;
    const focusedElement = event.target as HTMLElement;
    const treeItemElement =
        focusedElement.closest<HTMLElement>('[role="treeitem"]');

    activeTreeItemKey.value = treeItemElement?.dataset.nodeKey ?? null;

    if (treeItemElement && focusedElement !== treeItemElement) {
        treeRootElement
            .querySelectorAll<HTMLElement>('[role="treeitem"]')
            .forEach((otherTreeItemElement) => {
                otherTreeItemElement.tabIndex = -1;
            });
        treeItemElement.tabIndex = 0;
    }
}

function onTreeFocusOut(event: FocusEvent) {
    const treeRootElement = event.currentTarget as HTMLElement;
    const nextFocusedElement = event.relatedTarget as Node | null;

    if (!nextFocusedElement || !treeRootElement.contains(nextFocusedElement)) {
        activeTreeItemKey.value = null;
    }
}

async function filterFromTreeTypeahead(character: string) {
    filterValue.value += character;
    await nextTick();

    const filterInputElement =
        filterToolbar.value?.querySelector<HTMLInputElement>(
            ".tree-filter-input",
        );
    filterInputElement?.focus();
    filterInputElement?.setSelectionRange(
        filterValue.value.length,
        filterValue.value.length,
    );
}

function getTreeItemAccessibleName(node: TreeNode) {
    const lifecycleStateName = node.data
        ? getDisplayedLifecycleStateName(node.data)
        : undefined;

    return [node.label, node.iconLabel, lifecycleStateName]
        .filter(Boolean)
        .join(", ");
}

function findDisplayedNodeByKey(
    nodes: TreeNode[],
    nodeKey: string,
): TreeNode | undefined {
    for (const node of nodes) {
        if (node.key === nodeKey) {
            return node;
        }
        const matchingDescendant = node.children
            ? findDisplayedNodeByKey(node.children, nodeKey)
            : undefined;
        if (matchingDescendant) {
            return matchingDescendant;
        }
    }
}

function onTreeKeydownCapture(event: KeyboardEvent) {
    const treeItemElement = event.target as HTMLElement;
    const nodeKey = treeItemElement.dataset.nodeKey;
    if (
        event.key !== "ArrowRight" ||
        treeItemElement.getAttribute("role") !== "treeitem" ||
        !nodeKey ||
        expandedKeys.value[nodeKey]
    ) {
        return;
    }

    const node = findDisplayedNodeByKey(displayTree.value, nodeKey);
    const hasUnloadedChildren = node?.leaf === false && !node.children?.length;
    if (!node || !hasUnloadedChildren) {
        return;
    }

    event.preventDefault();
    event.stopPropagation();
    expandedKeys.value = { ...expandedKeys.value, [nodeKey]: true };
    onNodeExpand(node);
}

async function onNodeExpand(node: TreeNode) {
    const conceptId: string = node.data?.id;
    if (!conceptId || node.data?.top_concepts !== undefined) return;

    const concept = conceptStore.findConcept(conceptId);
    if (!concept || conceptStore.hasLoadedChildren(conceptId)) return;

    announce(
        $gettext(
            "Loading narrower concepts of %{label}",
            { label: node.label ?? "" },
            true,
        ),
    );
    const hasFetched = await fetchChildConcepts(node);
    if (hasFetched) {
        announce(
            $gettext(
                "Narrower concepts of %{label} loaded",
                { label: node.label ?? "" },
                true,
            ),
        );
    }
}

async function fetchChildConcepts(node: TreeNode): Promise<boolean> {
    const nodeKey = node.key as string;
    const childrenFetchKey = `children:${node.data.id}`;
    loadingNodeKeys.add(nodeKey);
    try {
        await conceptStore.loadChildren(node.data.id);
        clearTreeFetchFailure(childrenFetchKey);
        return true;
    } catch (error) {
        showTreeFetchFailure(
            childrenFetchKey,
            $gettext(
                "Unable to fetch narrower concepts of %{label}",
                { label: node.label ?? "" },
                true,
            ),
            error,
            async () => {
                await fetchChildConcepts(node);
            },
        );
        return false;
    } finally {
        loadingNodeKeys.delete(nodeKey);
    }
}

function showTreeFetchFailure(
    fetchKey: string,
    summary: string,
    error: unknown,
    retry: () => Promise<void>,
) {
    treeFetchFailure.value = { fetchKey, summary, error, retry };
}

function clearTreeFetchFailure(fetchKey: string) {
    if (treeFetchFailure.value?.fetchKey === fetchKey) {
        treeFetchFailure.value = null;
    }
}

async function retryTreeFetchFailure() {
    const failedFetch = treeFetchFailure.value;
    treeFetchFailure.value = null;
    await failedFetch?.retry();
}
</script>

<template>
    <div class="concept-tree-layout">
        <div class="filter-container">
            <div
                ref="filterToolbar"
                class="filter-toolbar"
            >
                <InputText
                    v-model="filterValue"
                    class="tree-filter-input"
                    type="text"
                    :placeholder="FILTER_CONCEPTS"
                    :aria-label="FILTER_CONCEPTS"
                />
                <Button
                    :icon="sortIcon"
                    :aria-label="
                        shouldSortByAscending
                            ? SORTED_ASCENDING
                            : SORTED_DESCENDING
                    "
                    variant="text"
                    size="small"
                    @click="shouldSortByAscending = !shouldSortByAscending"
                />
                <LifecycleStateFilter
                    v-model:selected-lifecycle-state-ids="
                        selectedLifecycleStateIds
                    "
                    :lifecycle-states="lifecycleStates"
                />
            </div>
            <Message
                v-if="isFilterCapped"
                severity="warn"
                :closable="false"
                class="filter-cap-message"
            >
                {{ FILTER_CAPPED_MESSAGE }}
            </Message>
            <FetchErrorMessage
                v-if="lifecycleStatesFetchError"
                class="tree-fetch-error"
                :summary="$gettext('Unable to fetch lifecycle states')"
                :error="lifecycleStatesFetchError"
                @retry="fetchTreeLifecycleStates"
            />
            <FetchErrorMessage
                v-if="treeFetchFailure"
                class="tree-fetch-error"
                :summary="treeFetchFailure.summary"
                :error="treeFetchFailure.error"
                @retry="retryTreeFetchFailure"
            />
        </div>

        <span
            :id="treeActionsHintId"
            class="p-hidden-accessible"
        >
            {{ PRESS_TAB_FOR_ACTIONS }}
        </span>
        <FetchErrorMessage
            v-if="conceptsFetchError"
            class="concepts-fetch-error"
            :summary="$gettext('Unable to fetch concepts')"
            :error="conceptsFetchError"
            @retry="retryFetchingConcepts"
        />
        <div
            v-else-if="!tree.length"
            class="skeleton-container"
        >
            <Skeleton
                v-for="number in SKELETON_ROW_COUNT"
                :key="number"
                class="skeleton-row"
            />
        </div>

        <Tree
            v-else
            v-model:selection-keys="selectedKeys"
            v-model:expanded-keys="expandedKeys"
            :value="displayTree"
            :aria-label="CONCEPT_HIERARCHY"
            class="concept-tree"
            selection-mode="single"
            :pt="{
                node: ({
                    instance,
                    context,
                }: TreePassThroughMethodOptions) => ({
                    'data-node-key': instance.node.key,
                    'aria-label': getTreeItemAccessibleName(instance.node),
                    'aria-describedby': treeActionsHintId,
                    'aria-selected': context.selected,
                    'aria-checked': undefined,
                }),
                nodeContent: ({ instance }: TreePassThroughMethodOptions) => {
                    let className;

                    if (instance.node.data.id === NEW) {
                        className = 'new-node';
                    }

                    return { class: className };
                },
                nodeIcon: ({ instance }: TreePassThroughMethodOptions) => {
                    return { ariaLabel: instance.node.iconLabel };
                },
                nodeLabel: {
                    style: { textWrap: 'nowrap' },
                },
                nodeToggleButton: ({
                    instance,
                }: TreePassThroughMethodOptions) => ({
                    class: {
                        'node-children-loading': loadingNodeKeys.has(
                            instance.node?.key as string,
                        ),
                    },
                }),
            }"
            @node-select="onNodeSelect"
            @node-expand="onNodeExpand"
            @focusin="onTreeFocusIn"
            @focusout="onTreeFocusOut"
            @keydown="onTreeKeydown"
            @keydown.capture="onTreeKeydownCapture"
        >
            <template #default="slotProps">
                <div :id="`tree-node-${slotProps.node.key}`">
                    <TreeRow
                        :id="slotProps.node.data.id"
                        v-model:focused-node="focusedNode"
                        :filter-value="
                            isFilterCapped ? '' : debouncedFilterValue
                        "
                        :node="slotProps.node"
                        :focus-label="FOCUS"
                        :unfocus-label="UNFOCUS"
                        :add-child-label="ADD_CHILD"
                        :delete-label="DELETE"
                        :export-label="EXPORT"
                        :action-tab-index="
                            slotProps.node.key === activeTreeItemKey ? 0 : -1
                        "
                    />
                </div>
            </template>
        </Tree>
    </div>
</template>

<style scoped>
.concept-tree-layout {
    height: 100%;
    display: flex;
    flex-direction: column;
    overflow: hidden;
}

.filter-container {
    padding: 1rem;
    background: var(--p-header-toolbar-background);
    border-bottom: 0.0625rem solid var(--p-content-border-color);
    margin-bottom: 0.5rem;
}

.filter-toolbar {
    display: flex;
    align-items: center;
    gap: 0.25rem;
}

.tree-filter-input {
    border-radius: 0.125rem;
    flex: 1;
    font-size: 0.875rem;
}

.filter-cap-message,
.tree-fetch-error {
    margin-top: 1rem;
}

.concepts-fetch-error {
    margin: 1rem;
}

.concept-tree {
    flex: 1 1 auto;
    min-height: 0;
    display: flex;
    flex-direction: column;
    overflow-y: hidden;
    padding: 0;
    font-size: var(--p-lingo-font-size-smallnormal);
}

:deep(.p-tree-root) {
    height: 100%;
}

.skeleton-container {
    flex: 1 1 auto;
    min-height: 0;
    display: flex;
    flex-direction: column;
    padding: var(--p-tree-padding);
    width: 100%;
    gap: 1rem;
    padding-top: 1rem;
}

.skeleton-container :deep(.p-skeleton.skeleton-row) {
    flex: 1 1 0;
    min-height: 1.75rem;
    height: 100%;
}

:deep(.new-node),
:deep(.new-node *) {
    background-color: var(--p-yellow-500) !important;
    color: var(--p-tree-node-color) !important;
}

:deep(.p-tree-node-content) {
    width: fit-content;
}

:deep(.p-tree-node-content) {
    border-radius: 0.25rem !important;
}

:deep(.p-tree-node-selected) {
    background: var(--p-header-button-background) !important;
    color: var(--p-header-button-color) !important;
}

:deep(.p-tree-node-selected .p-tree-node-icon) {
    color: var(--p-header-button-color) !important;
}

:deep(.p-tree-node-selected button) {
    color: var(--p-header-button-color) !important;
}

:deep(.p-tree-node-selected button:hover) {
    background: var(--p-header-button-background) !important;
}

:deep(.p-tree-node-selected.new-node) {
    background: var(--p-yellow-500) !important;
}

/* Spin the expand toggle icon while children are being fetched */
:deep(.node-children-loading .p-tree-node-toggle-icon) {
    animation: tree-toggle-spin 0.6s linear infinite;
    pointer-events: none;
}

@keyframes tree-toggle-spin {
    from {
        transform: rotate(0deg);
    }
    to {
        transform: rotate(360deg);
    }
}
</style>
