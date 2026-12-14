import { createPinia, setActivePinia } from "pinia";
import OpenVue from "openvue/config";
import Checkbox from "openvue/checkbox";
import { mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";

import SearchResults from "@/arches_lingo/components/advanced-search/SearchResults.vue";

import type { VueWrapper } from "@vue/test-utils";

import type { AdvancedSearchResponse } from "@/arches_lingo/types.ts";

vi.mock("vue3-gettext", () => ({
    useGettext: () => ({
        $gettext: (text: string, values?: Record<string, string>) =>
            values
                ? text.replace(
                      /%\{(\w+)\}/g,
                      (_placeholder, valueName: string) => values[valueName],
                  )
                : text,
        interpolate: (text: string) => text,
    }),
}));

vi.mock("vue-router", () => ({
    useRouter: () => ({ resolve: () => ({ href: "#" }) }),
}));

const PAGE_CONCEPT_IDS = ["concept-a", "concept-b"];

function searchResponse(): AdvancedSearchResponse {
    return {
        current_page: 2,
        total_pages: 3,
        results_per_page: PAGE_CONCEPT_IDS.length,
        total_results: 60,
        data: PAGE_CONCEPT_IDS.map((id) => ({
            id,
            labels: [],
            notes: [],
            uri: null,
            identifier: null,
            resource_instance_lifecycle_state_id: "",
            resource_instance_lifecycle_state_name: "",
        })),
    } as unknown as AdvancedSearchResponse;
}

function mountResults(props: {
    selectedIds: Set<string>;
    allResultsSelected: boolean;
}): VueWrapper {
    return mount(SearchResults, {
        props: {
            results: searchResponse(),
            loading: false,
            worksheetQuery: null,
            ...props,
        },
        global: {
            plugins: [OpenVue],
            stubs: {
                LifecycleStateBadge: true,
                ReconciliationWorksheetExportButton: true,
            },
        },
    });
}

describe("SearchResults selection", () => {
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
    });

    it("shows every result on the page as checked when all results are selected", () => {
        const wrapper = mountResults({
            selectedIds: new Set(),
            allResultsSelected: true,
        });

        const checkboxStates = wrapper
            .findAllComponents(Checkbox)
            .map((checkbox) => checkbox.props("modelValue"));

        expect(checkboxStates).toEqual([true, true]);
        expect(wrapper.text()).toContain("All results selected");
        wrapper.unmount();
    });

    it("emits select-all from the select all button", async () => {
        const wrapper = mountResults({
            selectedIds: new Set(),
            allResultsSelected: false,
        });

        const selectAllButton = wrapper
            .findAll("button")
            .find((button) => button.text() === "Select All");
        await selectAllButton?.trigger("click");

        expect(wrapper.emitted("select-all")).toHaveLength(1);
        wrapper.unmount();
    });
});
