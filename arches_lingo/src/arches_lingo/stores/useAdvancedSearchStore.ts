import { ref } from "vue";
import { defineStore } from "pinia";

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
// the page, so they survive the page remounting when the language changes.
export const useAdvancedSearchStore = defineStore("advancedSearch", () => {
    const queryGroup = ref<SearchGroup>(createEmptyQueryGroup());
    const searchResults = ref<AdvancedSearchResponse | null>(null);
    // The query behind searchResults, which edits to the form do not change
    // until the search runs again.
    const executedQuery = ref<AdvancedSearchQuery | null>(null);
    const currentPage = ref(1);
    const selectedConceptIds = ref<Set<string>>(new Set());
    const allResultsSelected = ref(false);
    const activeConceptSetId = ref<number | null>(null);
    const showSidePanel = ref(true);

    function resetSearch() {
        queryGroup.value = createEmptyQueryGroup();
        searchResults.value = null;
        executedQuery.value = null;
        currentPage.value = 1;
        selectedConceptIds.value = new Set();
        allResultsSelected.value = false;
        activeConceptSetId.value = null;
        showSidePanel.value = true;
    }

    return {
        queryGroup,
        searchResults,
        executedQuery,
        currentPage,
        selectedConceptIds,
        allResultsSelected,
        activeConceptSetId,
        showSidePanel,
        resetSearch,
    };
});
