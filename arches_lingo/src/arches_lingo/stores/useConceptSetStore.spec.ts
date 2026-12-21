import { createPinia, setActivePinia } from "pinia";
import { beforeEach, describe, expect, it, vi } from "vitest";

import {
    addToConceptSet,
    createConceptSet,
    deleteConceptSet,
    removeFromConceptSet,
} from "@/arches_lingo/api.ts";
import { useConceptSetStore } from "@/arches_lingo/stores/useConceptSetStore.ts";

import type { ConceptSetItem } from "@/arches_lingo/types.ts";

vi.mock("@/arches_lingo/api.ts", () => ({
    fetchConceptSets: vi.fn(),
    createConceptSet: vi.fn(),
    deleteConceptSet: vi.fn(),
    addToConceptSet: vi.fn(),
    removeFromConceptSet: vi.fn(),
}));

function conceptSetItem(id: number, memberCount = 0): ConceptSetItem {
    return {
        id,
        name: `Set ${id}`,
        description: "",
        member_count: memberCount,
        created: "2026-12-01T00:00:00Z",
        updated: "2026-12-01T00:00:00Z",
    };
}

describe("useConceptSetStore", () => {
    beforeEach(() => {
        setActivePinia(createPinia());
        vi.mocked(createConceptSet).mockReset();
        vi.mocked(deleteConceptSet).mockReset();
        vi.mocked(addToConceptSet).mockReset();
        vi.mocked(removeFromConceptSet).mockReset();
    });

    it("creates a set and puts it first in the list", async () => {
        const store = useConceptSetStore();
        store.conceptSets = [conceptSetItem(1)];
        vi.mocked(createConceptSet).mockResolvedValue(conceptSetItem(2));

        const created = await store.createSet("Set 2", "");

        expect(createConceptSet).toHaveBeenCalledWith("Set 2", "");
        expect(created.id).toBe(2);
        expect(store.conceptSets.map((setItem) => setItem.id)).toEqual([2, 1]);
    });

    it("keeps the list unchanged when creating a set fails", async () => {
        const store = useConceptSetStore();
        store.conceptSets = [conceptSetItem(1)];
        vi.mocked(createConceptSet).mockRejectedValue(
            new Error("Server error"),
        );

        await expect(store.createSet("Set 2", "")).rejects.toThrow(
            "Server error",
        );

        expect(store.conceptSets.map((setItem) => setItem.id)).toEqual([1]);
    });

    it("deletes a set from the list", async () => {
        const store = useConceptSetStore();
        store.conceptSets = [conceptSetItem(1), conceptSetItem(2)];
        vi.mocked(deleteConceptSet).mockResolvedValue(undefined);

        await store.deleteSet(1);

        expect(deleteConceptSet).toHaveBeenCalledWith(1);
        expect(store.conceptSets.map((setItem) => setItem.id)).toEqual([2]);
    });

    it("updates the member count from the add response", async () => {
        const store = useConceptSetStore();
        store.conceptSets = [conceptSetItem(1, 2)];
        vi.mocked(addToConceptSet).mockResolvedValue({
            added: 3,
            member_count: 5,
        });

        const result = await store.addConcepts(1, ["a", "b", "c"]);

        expect(addToConceptSet).toHaveBeenCalledWith(1, ["a", "b", "c"]);
        expect(result.added).toBe(3);
        expect(store.conceptSets[0].member_count).toBe(5);
    });

    it("updates the member count from the remove response", async () => {
        const store = useConceptSetStore();
        store.conceptSets = [conceptSetItem(1, 5)];
        vi.mocked(removeFromConceptSet).mockResolvedValue({ member_count: 4 });

        await store.removeConcepts(1, ["a"]);

        expect(removeFromConceptSet).toHaveBeenCalledWith(1, ["a"]);
        expect(store.conceptSets[0].member_count).toBe(4);
    });
});
