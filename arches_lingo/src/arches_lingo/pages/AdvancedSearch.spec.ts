import { createPinia, setActivePinia } from "pinia";
import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";

import AdvancedSearch from "@/arches_lingo/pages/AdvancedSearch.vue";
import ConceptSets from "@/arches_lingo/components/advanced-search/ConceptSets.vue";
import SavedSearches from "@/arches_lingo/components/advanced-search/SavedSearches.vue";
import SearchQueryBuilder from "@/arches_lingo/components/advanced-search/SearchQueryBuilder.vue";
import SearchResults from "@/arches_lingo/components/advanced-search/SearchResults.vue";

import { executeAdvancedSearch } from "@/arches_lingo/api.ts";
import { useConceptSetStore } from "@/arches_lingo/stores/useConceptSetStore.ts";

import type {
    AdvancedSearchQuery,
    ConceptSetItem,
    SearchGroup,
} from "@/arches_lingo/types.ts";

vi.mock("openvue/usetoast", () => ({
    useToast: () => ({ add: vi.fn() }),
}));

vi.mock("@/arches_lingo/composables/useMediaQuery.ts", async () => {
    const { ref } = await import("vue");
    return { useMediaQuery: () => ref(false) };
});

vi.mock("vue3-gettext", () => ({
    useGettext: () => ({
        $gettext: (text: string) => text,
        interpolate: (text: string) => text,
    }),
}));

vi.mock("@/arches_lingo/api.ts", async (importOriginal) => ({
    ...(await importOriginal<typeof import("@/arches_lingo/api.ts")>()),
    executeAdvancedSearch: vi.fn(async () => ({
        current_page: 1,
        total_pages: 1,
        results_per_page: 25,
        total_results: 0,
        data: [],
    })),
    fetchAdvancedSearchOptions: vi.fn(async () => ({
        languages: [],
        schemes: [],
        lifecycle_states: [],
    })),
    fetchControlledListOptions: vi.fn(async () => ({ items: [] })),
    fetchConceptSets: vi.fn(async () => ({ data: [] })),
}));

const SET_A_ID = 1;

function conceptSetItem(id: number, name: string): ConceptSetItem {
    return {
        id,
        name,
        description: "",
        member_count: 2,
        created: "2026-12-01T00:00:00Z",
        updated: "2026-12-01T00:00:00Z",
    };
}

function conceptSetCondition(setId: number, negated = false) {
    return {
        id: "set-condition",
        facet: "concept_set" as const,
        value: String(setId),
        negated,
    };
}

function labelCondition(value: string) {
    return { id: "label-condition", facet: "label" as const, value };
}

function groupOf(conditions: SearchGroup["conditions"]): SearchGroup {
    return { id: "group", operator: "and", conditions };
}

function searchResultsOf(conceptIds: string[]) {
    return {
        current_page: 1,
        total_pages: 1,
        results_per_page: conceptIds.length,
        total_results: conceptIds.length,
        data: conceptIds.map((id) => ({ id })),
    };
}

function mountPage() {
    return mount(AdvancedSearch, {
        global: {
            stubs: {
                PanelToggleHeader: true,
                Splitter: { template: "<div><slot /></div>" },
                SplitterPanel: { template: "<div><slot /></div>" },
                Panel: { template: "<div><slot /></div>" },
                SearchResults: true,
                SearchQueryBuilder: true,
                SavedSearches: true,
                ConceptSets: true,
            },
        },
    });
}

function activeSetIdOf(wrapper: ReturnType<typeof mountPage>): number | null {
    return wrapper.findComponent(ConceptSets).props("activeConceptSetId");
}

async function loadSetA(wrapper: ReturnType<typeof mountPage>) {
    wrapper.findComponent(ConceptSets).vm.$emit("load-set", SET_A_ID);
    await flushPromises();
}

async function editQueryWithoutSearching(
    wrapper: ReturnType<typeof mountPage>,
    query: SearchGroup,
) {
    wrapper
        .findComponent(SearchQueryBuilder)
        .vm.$emit("update:query-group", query);
    await flushPromises();
}

async function runQuery(
    wrapper: ReturnType<typeof mountPage>,
    query: SearchGroup,
) {
    const builder = wrapper.findComponent(SearchQueryBuilder);
    builder.vm.$emit("update:query-group", query);
    builder.vm.$emit("search");
    await flushPromises();
}

describe("AdvancedSearch active concept set", () => {
    beforeEach(() => {
        setActivePinia(createPinia());
        useConceptSetStore().conceptSets = [conceptSetItem(SET_A_ID, "Set A")];
    });

    it("keeps the set active while its own query is run", async () => {
        const wrapper = mountPage();
        await loadSetA(wrapper);

        await runQuery(wrapper, groupOf([conceptSetCondition(SET_A_ID)]));

        expect(activeSetIdOf(wrapper)).toBe(SET_A_ID);
        wrapper.unmount();
    });

    it("clears the set when a different query runs", async () => {
        const wrapper = mountPage();
        await loadSetA(wrapper);

        await runQuery(wrapper, groupOf([labelCondition("Xylophone")]));

        expect(activeSetIdOf(wrapper)).toBeNull();
        wrapper.unmount();
    });

    it("clears the set when its condition is negated", async () => {
        const wrapper = mountPage();
        await loadSetA(wrapper);

        await runQuery(wrapper, groupOf([conceptSetCondition(SET_A_ID, true)]));

        expect(activeSetIdOf(wrapper)).toBeNull();
        wrapper.unmount();
    });

    it("clears the set when another condition is added to it", async () => {
        const wrapper = mountPage();
        await loadSetA(wrapper);

        await runQuery(
            wrapper,
            groupOf([
                conceptSetCondition(SET_A_ID),
                labelCondition("Xylophone"),
            ]),
        );

        expect(activeSetIdOf(wrapper)).toBeNull();
        wrapper.unmount();
    });

    it("clears the set when a saved search loads", async () => {
        const wrapper = mountPage();
        await loadSetA(wrapper);

        const savedQuery: AdvancedSearchQuery = {
            operator: "and",
            conditions: [labelCondition("Xylophone")],
        };
        wrapper
            .findComponent(SavedSearches)
            .vm.$emit("load-search", savedQuery);
        await flushPromises();

        expect(activeSetIdOf(wrapper)).toBeNull();
        wrapper.unmount();
    });

    it("ignores an earlier set's results that arrive after a later set's", async () => {
        const SET_B_ID = 2;
        useConceptSetStore().conceptSets = [
            conceptSetItem(SET_A_ID, "Set A"),
            conceptSetItem(SET_B_ID, "Set B"),
        ];
        const resolvers: ((value: unknown) => void)[] = [];
        const pendingSearch = () =>
            new Promise((resolve) => {
                resolvers.push(resolve);
            }) as ReturnType<typeof executeAdvancedSearch>;
        vi.mocked(executeAdvancedSearch)
            .mockImplementationOnce(pendingSearch)
            .mockImplementationOnce(pendingSearch);
        const wrapper = mountPage();
        const conceptSets = wrapper.findComponent(ConceptSets);
        conceptSets.vm.$emit("load-set", SET_A_ID);
        conceptSets.vm.$emit("load-set", SET_B_ID);
        await flushPromises();

        const [resolveSetA, resolveSetB] = resolvers;
        resolveSetB(searchResultsOf(["member-of-b"]));
        await flushPromises();
        resolveSetA(searchResultsOf(["member-of-a"]));
        await flushPromises();

        expect(activeSetIdOf(wrapper)).toBe(SET_B_ID);
        expect(
            wrapper.findComponent(SearchResults).props("results")?.data,
        ).toEqual([{ id: "member-of-b" }]);
        wrapper.unmount();
    });

    it("offers no set to remove from while that set's search is loading", async () => {
        const wrapper = mountPage();
        vi.mocked(executeAdvancedSearch).mockResolvedValueOnce(
            searchResultsOf(["stone-concept"]),
        );
        await runQuery(wrapper, groupOf([labelCondition("stone")]));
        vi.mocked(executeAdvancedSearch).mockImplementationOnce(
            () => new Promise(() => {}),
        );

        wrapper.findComponent(ConceptSets).vm.$emit("load-set", SET_A_ID);
        wrapper.findComponent(SearchResults).vm.$emit("select-all");
        await flushPromises();

        expect(activeSetIdOf(wrapper)).toBeNull();
        wrapper.unmount();
    });

    it("clears the set when it is deleted", async () => {
        const wrapper = mountPage();
        await loadSetA(wrapper);

        useConceptSetStore().conceptSets = [];
        await flushPromises();

        expect(activeSetIdOf(wrapper)).toBeNull();
        wrapper.unmount();
    });
});

describe("AdvancedSearch executed query and selection", () => {
    beforeEach(() => {
        setActivePinia(createPinia());
        useConceptSetStore().conceptSets = [];
        vi.mocked(executeAdvancedSearch).mockClear();
    });

    it("adds all results from the query that ran, not unsent edits", async () => {
        const wrapper = mountPage();
        vi.mocked(executeAdvancedSearch).mockResolvedValueOnce(
            searchResultsOf(["concept-1"]),
        );
        await runQuery(wrapper, groupOf([labelCondition("Xylophone")]));
        await editQueryWithoutSearching(
            wrapper,
            groupOf([labelCondition("Other")]),
        );

        wrapper.findComponent(SearchResults).vm.$emit("select-all");
        await flushPromises();

        const queryForSet = wrapper
            .findComponent(ConceptSets)
            .props("currentQueryForSet");
        expect(queryForSet?.conditions).toEqual([
            expect.objectContaining({ value: "Xylophone" }),
        ]);
        wrapper.unmount();
    });

    it("pages through the query that ran, not unsent edits", async () => {
        const wrapper = mountPage();
        await runQuery(wrapper, groupOf([labelCondition("Xylophone")]));
        await editQueryWithoutSearching(
            wrapper,
            groupOf([labelCondition("Other")]),
        );

        wrapper.findComponent(SearchResults).vm.$emit("page-change", 2);
        await flushPromises();

        const [pagedQuery, pagedNumber] = vi
            .mocked(executeAdvancedSearch)
            .mock.calls.at(-1)!;
        expect(pagedQuery.conditions).toEqual([
            expect.objectContaining({ value: "Xylophone" }),
        ]);
        expect(pagedNumber).toBe(2);
        wrapper.unmount();
    });

    it("clears the selection when a new search runs", async () => {
        const wrapper = mountPage();
        await runQuery(wrapper, groupOf([labelCondition("Xylophone")]));
        wrapper
            .findComponent(SearchResults)
            .vm.$emit("toggle-select", "concept-1");
        await flushPromises();

        await runQuery(wrapper, groupOf([labelCondition("Other")]));

        expect(
            wrapper.findComponent(ConceptSets).props("selectedConceptIds").size,
        ).toBe(0);
        wrapper.unmount();
    });

    it("keeps the rest of the page selected when one result is unchecked", async () => {
        const wrapper = mountPage();
        vi.mocked(executeAdvancedSearch).mockResolvedValueOnce(
            searchResultsOf(["concept-1", "concept-2"]),
        );
        await runQuery(wrapper, groupOf([labelCondition("Xylophone")]));
        wrapper.findComponent(SearchResults).vm.$emit("select-all");
        vi.mocked(executeAdvancedSearch).mockResolvedValueOnce(
            searchResultsOf(["concept-3", "concept-4"]),
        );
        wrapper.findComponent(SearchResults).vm.$emit("page-change", 2);
        await flushPromises();

        wrapper
            .findComponent(SearchResults)
            .vm.$emit("toggle-select", "concept-3");
        await flushPromises();

        const concepts = wrapper.findComponent(ConceptSets);
        expect(concepts.props("allResultsSelected")).toBe(false);
        expect([...concepts.props("selectedConceptIds")]).toEqual([
            "concept-4",
        ]);
        wrapper.unmount();
    });

    it("clears the selection after concepts are removed from a set", async () => {
        const wrapper = mountPage();
        await runQuery(wrapper, groupOf([labelCondition("Xylophone")]));
        wrapper
            .findComponent(SearchResults)
            .vm.$emit("toggle-select", "concept-1");
        await flushPromises();

        wrapper.findComponent(ConceptSets).vm.$emit("concepts-removed");
        await flushPromises();

        expect(
            wrapper.findComponent(ConceptSets).props("selectedConceptIds").size,
        ).toBe(0);
        wrapper.unmount();
    });

    it("clears the selection and the set's query when a saved search loads", async () => {
        const wrapper = mountPage();
        vi.mocked(executeAdvancedSearch).mockResolvedValueOnce(
            searchResultsOf(["member-of-a"]),
        );
        await loadSetA(wrapper);
        wrapper.findComponent(SearchResults).vm.$emit("select-all");
        await flushPromises();

        const conceptSets = wrapper.findComponent(ConceptSets);
        expect(conceptSets.props("allResultsSelected")).toBe(true);

        const savedQuery: AdvancedSearchQuery = {
            operator: "or",
            conditions: [labelCondition("amphora")],
        };
        wrapper
            .findComponent(SavedSearches)
            .vm.$emit("load-search", savedQuery);
        await flushPromises();

        expect(conceptSets.props("allResultsSelected")).toBe(false);
        expect(conceptSets.props("currentQueryForSet")).toBeNull();
        expect(conceptSets.props("selectedConceptIds").size).toBe(0);
        wrapper.unmount();
    });
});
