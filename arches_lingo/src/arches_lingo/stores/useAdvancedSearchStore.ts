import { ref, watch } from "vue";
import { defineStore } from "pinia";

import { executeAdvancedSearch } from "@/arches_lingo/api.ts";
import { useUserStore } from "@/arches_lingo/stores/useUserStore.ts";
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
    const userStore = useUserStore();

    const queryGroup = ref<SearchGroup>(createEmptyQueryGroup());
    const searchResults = ref<AdvancedSearchResponse | null>(null);
    // The query behind searchResults, which edits to the form do not change
    // until the search runs again.
    const executedQuery = ref<AdvancedSearchQuery | null>(null);
    // The query of the latest search started, which a remount runs again.
    const requestedQuery = ref<AdvancedSearchQuery | null>(null);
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
        requestedQuery.value = queryCopy;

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

    // Clears everything and drops a search still loading, so nothing carries
    // over to the next person signed in on this tab.
    function reset() {
        latestSearchRequestId++;
        queryGroup.value = createEmptyQueryGroup();
        searchResults.value = null;
        executedQuery.value = null;
        requestedQuery.value = null;
        searchError.value = undefined;
        isSearching.value = false;
        currentPage.value = 1;
        selectedConceptIds.value = new Set();
        allResultsSelected.value = false;
        activeConceptSetId.value = null;
        showSidePanel.value = true;
    }

    watch(
        () => userStore.user?.username,
        (username, previousUsername) => {
            if (
                previousUsername !== undefined &&
                username !== previousUsername
            ) {
                reset();
            }
        },
    );

    return {
        queryGroup,
        searchResults,
        executedQuery,
        requestedQuery,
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
