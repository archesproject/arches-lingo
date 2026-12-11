<script setup lang="ts">
import { computed, onMounted, ref, useTemplateRef, watch } from "vue";
import { useGettext } from "vue3-gettext";

import Panel from "openvue/panel";
import Splitter from "openvue/splitter";
import SplitterPanel from "openvue/splitterpanel";

import SearchQueryBuilder from "@/arches_lingo/components/advanced-search/SearchQueryBuilder.vue";
import SearchResults from "@/arches_lingo/components/advanced-search/SearchResults.vue";
import SavedSearches from "@/arches_lingo/components/advanced-search/SavedSearches.vue";
import ConceptSets from "@/arches_lingo/components/advanced-search/ConceptSets.vue";
import FetchErrorMessage from "@/arches_lingo/components/generic/FetchErrorMessage.vue";
import PanelToggleHeader from "@/arches_lingo/components/generic/PanelToggleHeader.vue";

import { useMediaQuery } from "@/arches_lingo/composables/useMediaQuery.ts";

import {
    executeAdvancedSearch,
    fetchAdvancedSearchOptions,
    fetchControlledListOptions,
} from "@/arches_lingo/api.ts";
import {
    LABEL_TYPE_LIST_ID,
    NARROW_SCREEN_MEDIA_QUERY,
    NOTE_TYPE_LIST_ID,
    CONCEPT_TYPE_LIST_ID,
} from "@/arches_lingo/constants.ts";
import { useConceptSetStore } from "@/arches_lingo/stores/useConceptSetStore.ts";
import { useLanguageStore } from "@/arches_lingo/stores/useLanguageStore.ts";
import { useUserStore } from "@/arches_lingo/stores/useUserStore.ts";

import { storeToRefs } from "pinia";

import {
    generateConditionId,
    getSplitterGutterPassThrough,
} from "@/arches_lingo/utils.ts";
import { useFetchState } from "@/arches_lingo/composables/useFetchState.ts";
import { getItemLabel } from "@/arches_controlled_lists/utils.ts";

import type { Labellable } from "@/arches_controlled_lists/types.ts";
import type {
    AdvancedSearchOptions,
    AdvancedSearchQuery,
    AdvancedSearchResponse,
    ControlledListOption,
    SearchCondition,
    SearchGroup,
} from "@/arches_lingo/types.ts";

const { selectedLanguage, systemLanguage } = storeToRefs(useLanguageStore());
const userStore = useUserStore();
const { isAnonymous, isEditor } = storeToRefs(userStore);

const { $gettext } = useGettext();
const isNarrowScreen = useMediaQuery(NARROW_SCREEN_MEDIA_QUERY);

const conceptSetsRef =
    useTemplateRef<InstanceType<typeof ConceptSets>>("conceptSetsRef");

const searchOptions = ref<AdvancedSearchOptions>({
    languages: [],
    schemes: [],
    lifecycle_states: [],
    label_types: [],
    note_types: [],
    concept_types: [],
});

const conceptSetStore = useConceptSetStore();
const { conceptSets } = storeToRefs(conceptSetStore);

const queryGroup = ref<SearchGroup>({
    id: generateConditionId(),
    operator: "and",
    conditions: [
        {
            id: generateConditionId(),
            facet: "label",
            value: "",
        } as SearchCondition,
    ],
});

const searchResults = ref<AdvancedSearchResponse | null>(null);
// The query behind searchResults, which edits to the form do not change until
// the search runs again.
const executedQuery = ref<AdvancedSearchQuery | null>(null);
// A query with no conditions matches every concept, too broad for a worksheet.
const worksheetQuery = computed(() =>
    isEditor.value && executedQuery.value?.conditions.length
        ? executedQuery.value
        : null,
);
const searchError = ref<unknown>();
const { fetchError: searchOptionsError, trackFetch: trackSearchOptionsFetch } =
    useFetchState();
const isSearching = ref(false);
const currentPage = ref(1);
const selectedConceptIds = ref<Set<string>>(new Set());
const allResultsSelected = ref(false);
const activeConceptSetId = ref<number | null>(null);
const showSidePanel = ref(true);

const currentQueryForSet = computed(() =>
    allResultsSelected.value ? executedQuery.value : null,
);

// Derived from the query that ran, so it can't drift from the results while a
// set's search is still loading.
const removableConceptSetId = computed(() => {
    if (activeConceptSetId.value === null || executedQuery.value === null) {
        return null;
    }
    if (!isQueryForConceptSet(executedQuery.value, activeConceptSetId.value)) {
        return null;
    }
    return activeConceptSetId.value;
});

function flattenListItems(items: Labellable[]): ControlledListOption[] {
    const result: ControlledListOption[] = [];
    for (const item of items) {
        const typedItem = item as Labellable & {
            id: string;
            children?: Labellable[];
        };
        result.push({
            label:
                getItemLabel(
                    item,
                    selectedLanguage.value.code,
                    systemLanguage.value.code,
                ).value || typedItem.id,
            value: typedItem.id,
        });
        if (typedItem.children && Array.isArray(typedItem.children)) {
            result.push(...flattenListItems(typedItem.children));
        }
    }
    return result;
}

async function loadSearchOptions() {
    await trackSearchOptionsFetch(async () => {
        const [options, labelList, noteList, conceptTypeList] =
            await Promise.all([
                fetchAdvancedSearchOptions(),
                fetchControlledListOptions(LABEL_TYPE_LIST_ID),
                fetchControlledListOptions(NOTE_TYPE_LIST_ID),
                fetchControlledListOptions(CONCEPT_TYPE_LIST_ID),
            ]);

        searchOptions.value = {
            ...options,
            label_types: [],
            note_types: [],
            concept_types: [],
        };

        if (labelList?.items) {
            searchOptions.value.label_types = flattenListItems(labelList.items);
        }
        if (noteList?.items) {
            searchOptions.value.note_types = flattenListItems(noteList.items);
        }
        if (conceptTypeList?.items) {
            searchOptions.value.concept_types = flattenListItems(
                conceptTypeList.items,
            );
        }
    });
}

function buildQuery(): AdvancedSearchQuery {
    return {
        operator: queryGroup.value.operator,
        conditions: queryGroup.value.conditions,
    };
}

// "Remove from Set" acts on the active set, so the set stays active only while
// the query is exactly that set's condition.
function isQueryForConceptSet(
    query: AdvancedSearchQuery,
    conceptSetId: number,
): boolean {
    const [onlyCondition, ...otherConditions] = query.conditions;
    return (
        otherConditions.length === 0 &&
        onlyCondition !== undefined &&
        "facet" in onlyCondition &&
        onlyCondition.facet === "concept_set" &&
        !onlyCondition.negated &&
        String(onlyCondition.value) === String(conceptSetId)
    );
}

function clearActiveSetUnlessQueryIsForIt(query: AdvancedSearchQuery) {
    if (
        activeConceptSetId.value !== null &&
        !isQueryForConceptSet(query, activeConceptSetId.value)
    ) {
        activeConceptSetId.value = null;
    }
}

let latestSearchRequestId = 0;

// Only the latest search may set the results: an earlier one finishing last
// would replace the newer one's.
async function runSearch(query: AdvancedSearchQuery, page: number) {
    const searchRequestId = ++latestSearchRequestId;
    isSearching.value = true;
    currentPage.value = page;
    // A copy: the query shares its conditions array with the form.
    const queryCopy: AdvancedSearchQuery = JSON.parse(JSON.stringify(query));

    try {
        const results = await executeAdvancedSearch(queryCopy, page, 25);
        if (searchRequestId !== latestSearchRequestId) return;
        searchResults.value = results;
        executedQuery.value = queryCopy;
        searchError.value = undefined;
    } catch (error) {
        if (searchRequestId !== latestSearchRequestId) return;
        searchError.value = error;
        searchResults.value = null;
        // Kept so Retry can re-run the failed query on the same page.
        executedQuery.value = queryCopy;
    } finally {
        if (searchRequestId === latestSearchRequestId) {
            isSearching.value = false;
        }
    }
}

async function executeSearch() {
    const query = buildQuery();
    clearActiveSetUnlessQueryIsForIt(query);
    selectedConceptIds.value = new Set();
    allResultsSelected.value = false;
    await runSearch(query, 1);
}

async function changePage(page: number) {
    if (executedQuery.value === null) return;
    await runSearch(executedQuery.value, page);
}

function clearSearch() {
    searchError.value = undefined;
    queryGroup.value = {
        id: generateConditionId(),
        operator: "and",
        conditions: [
            {
                id: generateConditionId(),
                facet: "label",
                value: "",
            } as SearchCondition,
        ],
    };
    searchResults.value = null;
    selectedConceptIds.value = new Set();
    allResultsSelected.value = false;
    currentPage.value = 1;
    activeConceptSetId.value = null;
}

function currentPageConceptIds(): Set<string> {
    return new Set(searchResults.value?.data.map((item) => item.id) ?? []);
}

// Unchecking one result leaves all-results mode. The rest of the page that
// showed as selected stays selected; other pages are not kept.
function toggleSelectConcept(id: string) {
    const newSet = new Set(
        allResultsSelected.value
            ? currentPageConceptIds()
            : selectedConceptIds.value,
    );
    allResultsSelected.value = false;
    if (newSet.has(id)) {
        newSet.delete(id);
    } else {
        newSet.add(id);
    }
    selectedConceptIds.value = newSet;
}

// In all-results mode, narrows the selection to this page.
function selectPage() {
    const pageConceptIds = currentPageConceptIds();
    if (allResultsSelected.value) {
        allResultsSelected.value = false;
        selectedConceptIds.value = pageConceptIds;
        return;
    }
    selectedConceptIds.value = new Set([
        ...selectedConceptIds.value,
        ...pageConceptIds,
    ]);
}

function selectAll() {
    if (!searchResults.value?.total_results) return;
    allResultsSelected.value = true;
    const newSet = new Set(selectedConceptIds.value);
    for (const item of searchResults.value.data) {
        newSet.add(item.id);
    }
    selectedConceptIds.value = newSet;
}

function deselectAll() {
    allResultsSelected.value = false;
    selectedConceptIds.value = new Set();
}

function loadSavedSearch(query: AdvancedSearchQuery) {
    searchError.value = undefined;
    queryGroup.value = {
        id: generateConditionId(),
        operator: query.operator,
        conditions: query.conditions,
    };
    searchResults.value = null;
    selectedConceptIds.value = new Set();
    allResultsSelected.value = false;
    activeConceptSetId.value = null;
}

watch(conceptSets, (sets) => {
    const activeSetWasDeleted =
        activeConceptSetId.value !== null &&
        !sets.some((setItem) => setItem.id === activeConceptSetId.value);
    if (activeSetWasDeleted) {
        activeConceptSetId.value = null;
    }
});

function loadConceptSet(conceptSetId: number) {
    allResultsSelected.value = false;
    selectedConceptIds.value = new Set();
    activeConceptSetId.value = conceptSetId;
    queryGroup.value = {
        id: generateConditionId(),
        operator: "and",
        conditions: [
            {
                id: generateConditionId(),
                facet: "concept_set",
                value: String(conceptSetId),
            } as SearchCondition,
        ],
    };
    executeSearch();
}

async function onConceptsRemoved() {
    selectedConceptIds.value = new Set();
    allResultsSelected.value = false;
    if (executedQuery.value !== null) {
        await runSearch(executedQuery.value, currentPage.value);
    }
}

onMounted(loadSearchOptions);
</script>

<template>
    <div class="advanced-search">
        <PanelToggleHeader
            v-model:is-panel-visible="showSidePanel"
            icon="pi pi-search"
            hide-panel-icon="pi pi-angle-double-right"
            show-panel-icon="pi pi-objects-column"
            :title="$gettext('Advanced Search')"
            :hide-panel-label="$gettext('Hide Saved Searches & Sets')"
            :show-panel-label="$gettext('Show Saved Searches & Sets')"
            :can-toggle-panel="!isAnonymous"
            panel-id="advanced-search-side-panel"
        />

        <Splitter
            class="search-splitter"
            :layout="isNarrowScreen ? 'vertical' : 'horizontal'"
            :pt="
                getSplitterGutterPassThrough({
                    label: $gettext('Resize the Saved Searches & Sets panel'),
                    primaryPanelId: 'advanced-search-content',
                    layout: isNarrowScreen ? 'vertical' : 'horizontal',
                    isVisible: showSidePanel && !isAnonymous,
                })
            "
        >
            <SplitterPanel :size="75">
                <div
                    id="advanced-search-content"
                    class="search-content"
                >
                    <FetchErrorMessage
                        v-if="searchOptionsError"
                        :subject="$gettext('search options')"
                        :error="searchOptionsError"
                        @retry="loadSearchOptions"
                    />
                    <SearchQueryBuilder
                        v-else
                        :query-group="queryGroup"
                        :options="searchOptions"
                        :concept-sets="conceptSets"
                        :is-searching="isSearching"
                        @update:query-group="queryGroup = $event"
                        @search="executeSearch()"
                        @clear="clearSearch"
                    />

                    <!-- Search Results Section -->
                    <Panel
                        v-if="searchResults || isSearching || searchError"
                        :header="$gettext('Results')"
                        class="results-panel"
                    >
                        <FetchErrorMessage
                            v-if="searchError && !isSearching"
                            :subject="$gettext('search results')"
                            :error="searchError"
                            @retry="changePage(currentPage)"
                        />
                        <SearchResults
                            v-else
                            :results="searchResults"
                            :loading="isSearching"
                            :selected-ids="selectedConceptIds"
                            :all-results-selected="allResultsSelected"
                            :worksheet-query="worksheetQuery"
                            @page-change="changePage($event)"
                            @toggle-select="toggleSelectConcept"
                            @select-page="selectPage"
                            @select-all="selectAll"
                            @deselect-all="deselectAll"
                        />
                    </Panel>
                </div>
            </SplitterPanel>

            <SplitterPanel
                v-show="showSidePanel && !isAnonymous"
                :size="25"
            >
                <div
                    id="advanced-search-side-panel"
                    class="side-panel"
                >
                    <Panel
                        :header="$gettext('Saved')"
                        toggleable
                        class="side-section"
                    >
                        <SavedSearches
                            :current-query="buildQuery()"
                            @load-search="loadSavedSearch"
                        />
                    </Panel>

                    <Panel
                        :header="$gettext('Concept Sets')"
                        toggleable
                        class="side-section"
                    >
                        <ConceptSets
                            ref="conceptSetsRef"
                            :selected-concept-ids="selectedConceptIds"
                            :active-concept-set-id="removableConceptSetId"
                            :all-results-selected="allResultsSelected"
                            :current-query-for-set="currentQueryForSet"
                            :total-results="searchResults?.total_results ?? 0"
                            @load-set="loadConceptSet"
                            @concepts-removed="onConceptsRemoved"
                        />
                    </Panel>
                </div>
            </SplitterPanel>
        </Splitter>
    </div>
</template>

<style scoped>
.advanced-search {
    display: flex;
    flex-direction: column;
    height: 100%;
    overflow: hidden;
    font-family: var(--p-lingo-font-family);
}

.search-splitter {
    flex: 1 1 auto;
    border: none;
    overflow: hidden;
    border-radius: 0;
}

.search-content {
    display: flex;
    flex-direction: column;
    gap: 1rem;
    padding: 1rem;
    height: 100%;
    overflow: hidden;
}

.results-panel {
    flex: 1 1 auto;
    overflow: hidden;
    display: flex;
    flex-direction: column;
    min-height: 0;
}

.results-panel :deep(.p-panel-header) {
    font-size: var(--p-lingo-font-size-medium);
    font-weight: var(--p-lingo-font-weight-normal);
    border-radius: 0.125rem 0.125rem 0 0;
    flex-shrink: 0;
}

.results-panel :deep(.p-panel-content-container) {
    flex: 1 1 auto;
    min-height: 0;
    overflow: hidden;
    display: flex;
    flex-direction: column;
}

.results-panel :deep(.p-panel-content-wrapper) {
    flex: 1 1 auto;
    display: flex;
    flex-direction: column;
    min-height: 0;
}

.results-panel :deep(.p-panel-content) {
    flex: 1 1 auto;
    overflow: hidden;
    display: flex;
    flex-direction: column;
    min-height: 0;
}

.side-panel {
    display: flex;
    flex-direction: column;
    gap: 0;
    height: 100%;
    overflow: auto;
}

.side-section {
    flex-shrink: 0;
}

.side-section :deep(.p-panel) {
    border-radius: 0.125rem;
}

.side-section :deep(.p-panel-header) {
    font-size: var(--p-lingo-font-size-medium);
    font-weight: var(--p-lingo-font-weight-normal);
}

.advanced-search :deep(.p-button) {
    border-radius: 0.125rem;
    font-family: var(--p-lingo-font-family);
}

.advanced-search :deep(.p-select),
.advanced-search :deep(.p-inputtext),
.advanced-search :deep(.p-textarea),
.advanced-search :deep(.p-multiselect) {
    border-radius: 0.125rem;
}

.advanced-search :deep(.p-panel) {
    border-radius: 0.125rem;
}

.advanced-search :deep(.p-panel-header) {
    border-radius: 0.125rem 0.125rem 0 0;
}

.advanced-search :deep(.p-panel-content) {
    border-radius: 0 0 0.125rem 0.125rem;
}

.advanced-search :deep(.p-dialog) {
    border-radius: 0.125rem;
}

.advanced-search :deep(.p-dialog .p-button) {
    border-radius: 0.125rem;
}

@media (max-width: 960px) {
    .search-content {
        overflow: auto;
    }
}
</style>
