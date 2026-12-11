import { ref } from "vue";
import { defineStore } from "pinia";

import { executeAdvancedSearch } from "@/arches_lingo/api.ts";
import { generateConditionId } from "@/arches_lingo/utils.ts";

import type {
    AdvancedSearchQuery,
    AdvancedSearchResponse,
    SearchCondition,
    SearchGroup,
} from "@/arches_lingo/types.ts";

export function createEmptyQueryGroup(): SearchGroup {
    return {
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
}

// Advanced Search keeps its query, results and selection here rather than in
// the page, so they survive leaving the page and the page remounting when the
// language changes.
export const useAdvancedSearchStore = defineStore("advancedSearch", () => {
    const queryGroup = ref<SearchGroup>(createEmptyQueryGroup());
    const searchResults = ref<AdvancedSearchResponse | null>(null);
    // The query behind searchResults, which edits to the form do not change
    // until the search runs again.
    const executedQuery = ref<AdvancedSearchQuery | null>(null);
    const searchError = ref<unknown>();
    const isSearching = ref(false);
    const currentPage = ref(1);
    const selectedConceptIds = ref<Set<string>>(new Set());
    const allResultsSelected = ref(false);
    const activeConceptSetId = ref<number | null>(null);
    const showSidePanel = ref(true);

    // Kept in the store, not the page, so a search started before the page
    // remounted can't replace the results of one started after.
    let latestSearchRequestId = 0;

    // Only the latest search may set the results: an earlier one finishing
    // last would replace the newer one's.
    async function runSearch(query: AdvancedSearchQuery, page: number) {
        const searchRequestId = ++latestSearchRequestId;
        isSearching.value = true;
        currentPage.value = page;
        // A copy: the query shares its conditions array with the form.
        const queryCopy: AdvancedSearchQuery = JSON.parse(
            JSON.stringify(query),
        );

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

    return {
        queryGroup,
        searchResults,
        executedQuery,
        searchError,
        isSearching,
        currentPage,
        selectedConceptIds,
        allResultsSelected,
        activeConceptSetId,
        showSidePanel,
        runSearch,
    };
});
