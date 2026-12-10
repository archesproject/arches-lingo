import { describe, expect, it, vi } from "vitest";
import { flushPromises, mount } from "@vue/test-utils";
import { ref } from "vue";

vi.mock("@/arches_lingo/api.ts", () => ({
    executeAdvancedSearch: vi.fn().mockResolvedValue({
        data: [{ id: "concept-in-set" }],
        total_results: 1,
    }),
    fetchAdvancedSearchOptions: vi.fn().mockResolvedValue({}),
    fetchControlledListOptions: vi.fn().mockResolvedValue(null),
}));

vi.mock("@/arches_lingo/stores/useLanguageStore.ts", () => ({
    useLanguageStore: () => ({
        selectedLanguage: ref({ code: "en" }),
        systemLanguage: ref({ code: "en" }),
    }),
}));

vi.mock("@/arches_lingo/stores/useUserStore.ts", () => ({
    useUserStore: () => ({
        isAnonymous: ref(false),
        isEditor: ref(true),
    }),
}));

vi.mock("@/arches_lingo/composables/useMediaQuery.ts", () => ({
    useMediaQuery: () => ref(false),
}));

vi.mock("openvue/usetoast", () => ({
    useToast: () => ({ add: vi.fn() }),
}));

import AdvancedSearch from "@/arches_lingo/pages/AdvancedSearch.vue";
import ConceptSets from "@/arches_lingo/components/advanced-search/ConceptSets.vue";
import SavedSearches from "@/arches_lingo/components/advanced-search/SavedSearches.vue";
import SearchResults from "@/arches_lingo/components/advanced-search/SearchResults.vue";

function mountAdvancedSearch() {
    return mount(AdvancedSearch, {
        shallow: true,
        global: {
            renderStubDefaultSlot: true,
            mocks: { $gettext: (message: string) => message },
        },
    });
}

describe("loading a saved search", () => {
    it("leaves the previously loaded concept set and its selection behind", async () => {
        const wrapper = mountAdvancedSearch();
        await flushPromises();

        wrapper.findComponent(ConceptSets).vm.$emit("load-set", 7);
        await flushPromises();
        wrapper.findComponent(SearchResults).vm.$emit("select-all");
        await flushPromises();

        const conceptSets = wrapper.findComponent(ConceptSets);
        expect(conceptSets.props("activeConceptSetId")).toBe(7);
        expect(conceptSets.props("allResultsSelected")).toBe(true);

        wrapper.findComponent(SavedSearches).vm.$emit("load-search", {
            operator: "or",
            conditions: [{ id: "saved", facet: "label", value: "amphora" }],
        });
        await flushPromises();

        expect(conceptSets.props("activeConceptSetId")).toBeNull();
        expect(conceptSets.props("allResultsSelected")).toBe(false);
        expect(conceptSets.props("currentQueryForSet")).toBeNull();
        expect(conceptSets.props("selectedConceptIds").size).toBe(0);
    });
});
