import { createPinia, setActivePinia } from "pinia";
import OpenVue from "openvue/config";
import Select from "openvue/select";
import { flushPromises, mount, shallowMount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";

import ConceptSetDetailsFields from "@/arches_lingo/components/advanced-search/ConceptSetDetailsFields.vue";
import ConceptSets from "@/arches_lingo/components/advanced-search/ConceptSets.vue";

import {
    addToConceptSet,
    createConceptSet,
    executeAdvancedSearch,
    removeFromConceptSet,
} from "@/arches_lingo/api.ts";

import { useConceptSetStore } from "@/arches_lingo/stores/useConceptSetStore.ts";

import type {
    AdvancedSearchQuery,
    AdvancedSearchResponse,
    ConceptSetItem,
} from "@/arches_lingo/types.ts";

vi.mock("openvue/usetoast", () => ({
    useToast: () => ({ add: vi.fn() }),
}));

vi.mock("openvue/useconfirm", () => ({
    useConfirm: () => ({ require: vi.fn() }),
}));

vi.mock("vue3-gettext", () => ({
    useGettext: () => ({
        $gettext: (text: string, values?: Record<string, string>) =>
            values
                ? text.replace(
                      /%\{(\w+)\}/g,
                      (_placeholder, valueName: string) => values[valueName],
                  )
                : text,
    }),
}));

vi.mock("@/arches_lingo/api.ts", async (importOriginal) => ({
    ...(await importOriginal<typeof import("@/arches_lingo/api.ts")>()),
    fetchConceptSets: vi.fn(async () => ({ data: [] })),
    executeAdvancedSearch: vi.fn(),
    removeFromConceptSet: vi.fn(async () => ({ member_count: 0 })),
    createConceptSet: vi.fn(),
    addToConceptSet: vi.fn(async () => ({ added: 1, member_count: 1 })),
}));

function conceptSetItem(id: number, name: string): ConceptSetItem {
    return {
        id,
        name,
        description: "",
        member_count: 3,
        created: "2026-12-01T00:00:00Z",
        updated: "2026-12-01T00:00:00Z",
    };
}

function mountConceptSets(
    activeConceptSetId: number | null,
    selectedIds: string[],
) {
    return shallowMount(ConceptSets, {
        props: {
            selectedConceptIds: new Set(selectedIds),
            activeConceptSetId,
        },
    });
}

function removeButtonLabels(wrapper: ReturnType<typeof mountConceptSets>) {
    return wrapper
        .findAll("[label]")
        .map((element) => element.attributes("label") ?? "")
        .filter((label) => label.startsWith("Remove from"));
}

describe("ConceptSets remove-from-set button", () => {
    beforeEach(() => {
        setActivePinia(createPinia());
        useConceptSetStore().conceptSets = [
            conceptSetItem(1, "Alpha"),
            conceptSetItem(2, "Beta"),
        ];
    });

    it("names the active set and the selected count", () => {
        const wrapper = mountConceptSets(2, ["x", "y"]);

        expect(removeButtonLabels(wrapper)).toEqual(["Remove from Beta (2)"]);
        wrapper.unmount();
    });

    it("falls back to a generic label when the active set is not in the list", () => {
        const wrapper = mountConceptSets(99, ["x"]);

        expect(removeButtonLabels(wrapper)).toEqual(["Remove from Set (1)"]);
        wrapper.unmount();
    });
});

const SET_ALPHA_ID = 1;
const ALPHA_QUERY: AdvancedSearchQuery = {
    operator: "and",
    conditions: [
        { id: "set", facet: "concept_set", value: String(SET_ALPHA_ID) },
    ],
};

function searchResultsOf(ids: string[]): AdvancedSearchResponse {
    return {
        current_page: 1,
        total_pages: 1,
        results_per_page: ids.length,
        total_results: ids.length,
        data: ids.map((id) => ({ id })),
    } as unknown as AdvancedSearchResponse;
}

function mountActiveSet(props: {
    selectedIds: string[];
    allResultsSelected: boolean;
    totalResults: number;
}) {
    return mount(ConceptSets, {
        props: {
            selectedConceptIds: new Set(props.selectedIds),
            activeConceptSetId: SET_ALPHA_ID,
            allResultsSelected: props.allResultsSelected,
            currentQueryForSet: ALPHA_QUERY,
            totalResults: props.totalResults,
        },
        global: {
            plugins: [OpenVue],
            stubs: { ConfirmDialog: true },
        },
    });
}

function clickRemoveFromSet(wrapper: ReturnType<typeof mountActiveSet>) {
    const removeButton = wrapper
        .findAll("button")
        .find((button) => button.text().startsWith("Remove from"));
    return removeButton?.trigger("click");
}

describe("ConceptSets removing from the active set", () => {
    beforeEach(() => {
        setActivePinia(createPinia());
        useConceptSetStore().conceptSets = [
            conceptSetItem(SET_ALPHA_ID, "Alpha"),
        ];
        vi.mocked(executeAdvancedSearch).mockReset();
        vi.mocked(removeFromConceptSet).mockClear();
    });

    it("removes only the selected concepts when not all results are selected", async () => {
        const wrapper = mountActiveSet({
            selectedIds: ["a"],
            allResultsSelected: false,
            totalResults: 3,
        });

        await clickRemoveFromSet(wrapper);
        await flushPromises();

        expect(removeFromConceptSet).toHaveBeenCalledWith(SET_ALPHA_ID, ["a"]);
        expect(executeAdvancedSearch).not.toHaveBeenCalled();
        wrapper.unmount();
    });

    it("removes every result of the query when all results are selected", async () => {
        vi.mocked(executeAdvancedSearch).mockResolvedValue(
            searchResultsOf(["a", "b", "c"]),
        );
        const wrapper = mountActiveSet({
            selectedIds: ["a"],
            allResultsSelected: true,
            totalResults: 3,
        });

        await clickRemoveFromSet(wrapper);
        await flushPromises();

        expect(removeFromConceptSet).toHaveBeenCalledWith(SET_ALPHA_ID, [
            "a",
            "b",
            "c",
        ]);
        wrapper.unmount();
    });
});

const NEW_SET_OPTION_ID = -1;

describe("ConceptSets adding to a new set", () => {
    beforeEach(() => {
        Object.defineProperty(window, "matchMedia", {
            writable: true,
            value: vi.fn((query: string) => ({
                matches: false,
                media: query,
                addEventListener: vi.fn(),
                removeEventListener: vi.fn(),
            })),
        });
        setActivePinia(createPinia());
        useConceptSetStore().conceptSets = [];
        vi.mocked(createConceptSet).mockReset();
        vi.mocked(addToConceptSet).mockClear();
    });

    async function createSetFromAddDialog(name: string, description?: string) {
        vi.mocked(createConceptSet).mockResolvedValue(conceptSetItem(7, name));
        const wrapper = mount(ConceptSets, {
            props: {
                selectedConceptIds: new Set(["a"]),
                activeConceptSetId: null,
            },
            attachTo: document.body,
            global: {
                plugins: [OpenVue],
                stubs: { ConfirmDialog: true },
            },
        });

        const addToSetButton = wrapper
            .findAll("button")
            .find((button) => button.text() === "Add to Set");
        await addToSetButton?.trigger("click");
        await flushPromises();

        wrapper
            .findAllComponents(Select)
            .find((select) => select.props("optionLabel") === "name")
            ?.vm.$emit("update:modelValue", NEW_SET_OPTION_ID);
        await flushPromises();
        const detailsFields = wrapper.findComponent(ConceptSetDetailsFields);
        detailsFields.vm.$emit("update:name", name);
        if (description !== undefined) {
            detailsFields.vm.$emit("update:description", description);
        }
        await flushPromises();

        const confirmButton = Array.from(
            document.body.querySelectorAll("button"),
        ).find((button) => button.textContent?.trim() === "Add");
        confirmButton?.click();
        await flushPromises();
        return wrapper;
    }

    it("creates the set with the entered name and description, then adds the selection", async () => {
        const wrapper = await createSetFromAddDialog(
            "Mammals",
            "Warm-blooded animals",
        );

        expect(createConceptSet).toHaveBeenCalledWith(
            "Mammals",
            "Warm-blooded animals",
        );
        expect(addToConceptSet).toHaveBeenCalledWith(7, ["a"]);
        wrapper.unmount();
    });

    it("creates the set without a description when none is entered", async () => {
        const wrapper = await createSetFromAddDialog("Mammals");

        expect(createConceptSet).toHaveBeenCalledWith("Mammals", "");
        wrapper.unmount();
    });

    it("adds to the set it created when retried after a failed add", async () => {
        vi.mocked(addToConceptSet).mockRejectedValueOnce(new Error("failed"));
        const wrapper = await createSetFromAddDialog("Mammals");

        const confirmButton = Array.from(
            document.body.querySelectorAll("button"),
        ).find((button) => button.textContent?.trim() === "Add");
        confirmButton?.click();
        await flushPromises();

        expect(createConceptSet).toHaveBeenCalledTimes(1);
        expect(addToConceptSet).toHaveBeenLastCalledWith(7, ["a"]);
        wrapper.unmount();
    });
});
