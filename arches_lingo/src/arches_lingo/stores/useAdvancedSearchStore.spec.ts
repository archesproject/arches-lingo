import { nextTick } from "vue";
import { createPinia, setActivePinia } from "pinia";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { executeAdvancedSearch } from "@/arches_lingo/api.ts";
import { useAdvancedSearchStore } from "@/arches_lingo/stores/useAdvancedSearchStore.ts";
import { useUserStore } from "@/arches_lingo/stores/useUserStore.ts";

import type {
    AdvancedSearchQuery,
    AdvancedSearchResponse,
    User,
} from "@/arches_lingo/types.ts";

vi.mock("@/arches_lingo/api.ts", () => ({
    executeAdvancedSearch: vi.fn(),
    fetchUser: vi.fn(),
}));

function buildUser(username: string): User {
    return {
        first_name: "",
        last_name: "",
        username,
        email: "",
        is_lingo_editor: false,
        is_lingo_admin: false,
        is_lingo_exporter: false,
        is_anonymous: false,
        is_staff: false,
    };
}

function buildQuery(labelValue: string): AdvancedSearchQuery {
    return {
        operator: "and",
        conditions: [{ id: labelValue, facet: "label", value: labelValue }],
    } as AdvancedSearchQuery;
}

const searchResponse = { data: [] } as unknown as AdvancedSearchResponse;

describe("useAdvancedSearchStore", () => {
    beforeEach(() => {
        setActivePinia(createPinia());
        vi.mocked(executeAdvancedSearch).mockReset();
    });

    it("clears the search when a different user signs in", async () => {
        const userStore = useUserStore();
        userStore.setUser(buildUser("first"));
        const advancedSearchStore = useAdvancedSearchStore();
        vi.mocked(executeAdvancedSearch).mockResolvedValue(searchResponse);

        await advancedSearchStore.runSearch(buildQuery("bee"), 2);
        advancedSearchStore.selectedConceptIds = new Set(["concept"]);
        userStore.setUser(buildUser("second"));
        await nextTick();

        expect(advancedSearchStore.searchResults).toBeNull();
        expect(advancedSearchStore.executedQuery).toBeNull();
        expect(advancedSearchStore.requestedQuery).toBeNull();
        expect(advancedSearchStore.currentPage).toBe(1);
        expect(advancedSearchStore.selectedConceptIds.size).toBe(0);
    });

    it("keeps the search when the same user is fetched again", async () => {
        const userStore = useUserStore();
        userStore.setUser(buildUser("first"));
        const advancedSearchStore = useAdvancedSearchStore();
        vi.mocked(executeAdvancedSearch).mockResolvedValue(searchResponse);

        await advancedSearchStore.runSearch(buildQuery("bee"), 1);
        userStore.setUser(buildUser("first"));
        await nextTick();

        expect(advancedSearchStore.searchResults).toEqual(searchResponse);
    });

    it("drops a search still loading when the user changes", async () => {
        const userStore = useUserStore();
        userStore.setUser(buildUser("first"));
        const advancedSearchStore = useAdvancedSearchStore();
        let resolveSearch: (
            response: AdvancedSearchResponse,
        ) => void = () => {};
        vi.mocked(executeAdvancedSearch).mockReturnValue(
            new Promise((resolve) => (resolveSearch = resolve)),
        );

        const pendingSearch = advancedSearchStore.runSearch(
            buildQuery("bee"),
            1,
        );
        userStore.setUser(null);
        await nextTick();
        resolveSearch(searchResponse);
        await pendingSearch;

        expect(advancedSearchStore.searchResults).toBeNull();
        expect(advancedSearchStore.isSearching).toBe(false);
    });

    it("tracks the latest search started before its results arrive", async () => {
        const advancedSearchStore = useAdvancedSearchStore();
        vi.mocked(executeAdvancedSearch).mockResolvedValueOnce(searchResponse);
        await advancedSearchStore.runSearch(buildQuery("bee"), 1);
        vi.mocked(executeAdvancedSearch).mockReturnValue(new Promise(() => {}));

        advancedSearchStore.runSearch(buildQuery("oak"), 1);

        expect(advancedSearchStore.executedQuery).toEqual(buildQuery("bee"));
        expect(advancedSearchStore.requestedQuery).toEqual(buildQuery("oak"));
    });
});
