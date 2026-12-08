<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, useTemplateRef } from "vue";
import { useGettext } from "vue3-gettext";
import { useToast } from "openvue/usetoast";

import Panel from "openvue/panel";
import Splitter from "openvue/splitter";
import SplitterPanel from "openvue/splitterpanel";

import SearchQueryBuilder from "@/arches_lingo/components/advanced-search/SearchQueryBuilder.vue";
import SearchResults from "@/arches_lingo/components/advanced-search/SearchResults.vue";
import SavedSearches from "@/arches_lingo/components/advanced-search/SavedSearches.vue";
import ConceptSets from "@/arches_lingo/components/advanced-search/ConceptSets.vue";
import PanelToggleHeader from "@/arches_lingo/components/generic/PanelToggleHeader.vue";

import { useMediaQuery } from "@/arches_lingo/composables/useMediaQuery.ts";

import {
    executeAdvancedSearch,
    fetchAdvancedSearchOptions,
    fetchControlledListOptions,
} from "@/arches_lingo/api.ts";
import {
    DEFAULT_ERROR_TOAST_LIFE,
    ERROR,
    LABEL_TYPE_LIST_ID,
    NARROW_SCREEN_MEDIA_QUERY,
    NOTE_TYPE_LIST_ID,
    CONCEPT_TYPE_LIST_ID,
} from "@/arches_lingo/constants.ts";
import {
    createEmptyQueryGroup,
    useAdvancedSearchStore,
} from "@/arches_lingo/stores/useAdvancedSearchStore.ts";
import { useLanguageStore } from "@/arches_lingo/stores/useLanguageStore.ts";
import { useUserStore } from "@/arches_lingo/stores/useUserStore.ts";

import { storeToRefs } from "pinia";

import {
    generateConditionId,
    getSplitterGutterPassThrough,
} from "@/arches_lingo/utils.ts";
import { getItemLabel } from "@/arches_controlled_lists/utils.ts";

import type { Labellable } from "@/arches_controlled_lists/types.ts";
import type {
    AdvancedSearchOptions,
    AdvancedSearchQuery,
    ConceptSetItem,
    ControlledListOption,
    SearchCondition,
} from "@/arches_lingo/types.ts";

const languageStore = useLanguageStore();
const { selectedLanguage, systemLanguage } = storeToRefs(languageStore);
const userStore = useUserStore();
const { isAnonymous, isEditor } = storeToRefs(userStore);

const { $gettext } = useGettext();
const toast = useToast();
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

const conceptSets = ref<ConceptSetItem[]>([]);

const advancedSearchStore = useAdvancedSearchStore();
const {
    queryGroup,
    searchResults,
    executedQuery,
    currentPage,
    selectedConceptIds,
    allResultsSelected,
    activeConceptSetId,
    showSidePanel,
} = storeToRefs(advancedSearchStore);
const languageSwitchCountAtMount = languageStore.languageSwitchCount;
let isPageMounted = true;

// A query with no conditions matches every concept, too broad for a worksheet.
const worksheetQuery = computed(() =>
    isEditor.value && executedQuery.value?.conditions.length
        ? executedQuery.value
        : null,
);
const isSearching = ref(false);

const currentQueryForSet = computed(() =>
    allResultsSelected.value ? buildQuery() : null,
);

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
    try {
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
    } catch (error) {
        toast.add({
            severity: ERROR,
            life: DEFAULT_ERROR_TOAST_LIFE,
            summary: $gettext("Failed to load search options."),
            detail: error instanceof Error ? error.message : undefined,
        });
    }
}

function buildQuery(): AdvancedSearchQuery {
    return {
        operator: queryGroup.value.operator,
        conditions: queryGroup.value.conditions,
    };
}

async function executeSearch(page: number = 1) {
    await runSearch(buildQuery(), page);
}

async function runSearch(query: AdvancedSearchQuery, page: number) {
    isSearching.value = true;
    currentPage.value = page;

    try {
        const results = await executeAdvancedSearch(query, page, 25);
        // The store outlives this page; a search that ends after it unmounts
        // must not overwrite the next page's state.
        if (!isPageMounted) return;
        searchResults.value = results;
        // A copy: the query shares its conditions array with the form.
        executedQuery.value = JSON.parse(JSON.stringify(query));
    } catch (error) {
        if (!isPageMounted) return;
        toast.add({
            severity: ERROR,
            life: DEFAULT_ERROR_TOAST_LIFE,
            summary: $gettext("Search failed."),
            detail: error instanceof Error ? error.message : undefined,
        });
        searchResults.value = null;
        executedQuery.value = null;
    } finally {
        isSearching.value = false;
    }
}

function clearSearch() {
    queryGroup.value = createEmptyQueryGroup();
    searchResults.value = null;
    selectedConceptIds.value = new Set();
    allResultsSelected.value = false;
    currentPage.value = 1;
    activeConceptSetId.value = null;
}

function toggleSelectConcept(id: string) {
    allResultsSelected.value = false;
    const newSet = new Set(selectedConceptIds.value);
    if (newSet.has(id)) {
        newSet.delete(id);
    } else {
        newSet.add(id);
    }
    selectedConceptIds.value = newSet;
}

function selectAll() {
    if (!searchResults.value) return;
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
    queryGroup.value = {
        id: generateConditionId(),
        operator: query.operator,
        conditions: query.conditions,
    };
    searchResults.value = null;
    selectedConceptIds.value = new Set();
}

function onSetsUpdated(sets: ConceptSetItem[]) {
    conceptSets.value = sets;
}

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
    executeSearch(1);
}

function onConceptsRemoved() {
    executeSearch(currentPage.value);
}

onMounted(() => {
    loadSearchOptions();
    // Results the server localized are fetched again in the new language.
    if (executedQuery.value) {
        runSearch(executedQuery.value, currentPage.value);
    }
});

onBeforeUnmount(() => {
    isPageMounted = false;
    if (languageStore.languageSwitchCount === languageSwitchCountAtMount) {
        advancedSearchStore.resetSearch();
    }
});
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
                    <SearchQueryBuilder
                        :query-group="queryGroup"
                        :options="searchOptions"
                        :concept-sets="conceptSets"
                        :is-searching="isSearching"
                        @update:query-group="queryGroup = $event"
                        @search="executeSearch(1)"
                        @clear="clearSearch"
                    />

                    <!-- Search Results Section -->
                    <Panel
                        v-if="searchResults || isSearching"
                        :header="$gettext('Results')"
                        class="results-panel"
                    >
                        <SearchResults
                            :results="searchResults"
                            :loading="isSearching"
                            :selected-ids="selectedConceptIds"
                            :worksheet-query="worksheetQuery"
                            @page-change="executeSearch($event)"
                            @toggle-select="toggleSelectConcept"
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
                            :active-concept-set-id="activeConceptSetId"
                            :all-results-selected="allResultsSelected"
                            :current-query-for-set="currentQueryForSet"
                            :total-results="searchResults?.total_results ?? 0"
                            @load-set="loadConceptSet"
                            @sets-updated="onSetsUpdated"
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
