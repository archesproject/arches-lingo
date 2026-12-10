import { createPinia, setActivePinia } from "pinia";
import OpenVue from "openvue/config";
import { mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";

import SavedSearches from "@/arches_lingo/components/advanced-search/SavedSearches.vue";

import type { AdvancedSearchQuery } from "@/arches_lingo/types.ts";

vi.mock("openvue/usetoast", () => ({
    useToast: () => ({ add: vi.fn() }),
}));

vi.mock("openvue/useconfirm", () => ({
    useConfirm: () => ({ require: vi.fn() }),
}));

vi.mock("vue3-gettext", () => ({
    useGettext: () => ({
        $gettext: (text: string) => text,
        interpolate: (text: string) => text,
    }),
}));

vi.mock("@/arches_lingo/api.ts", async (importOriginal) => ({
    ...(await importOriginal<typeof import("@/arches_lingo/api.ts")>()),
    fetchSavedSearches: vi.fn(async () => ({ data: [] })),
}));

function mountWithQuery(currentQuery: AdvancedSearchQuery) {
    return mount(SavedSearches, {
        props: { currentQuery },
        global: {
            plugins: [OpenVue],
            stubs: { ConfirmDialog: true, Dialog: true },
        },
    });
}

function saveCurrentButton(wrapper: ReturnType<typeof mountWithQuery>) {
    const button = wrapper
        .findAll("button")
        .find((candidate) => candidate.text() === "Save Current");
    return button?.element as HTMLButtonElement | undefined;
}

describe("SavedSearches save button", () => {
    beforeEach(() => {
        setActivePinia(createPinia());
    });

    it("is disabled when the query has no criteria", () => {
        const wrapper = mountWithQuery({ operator: "and", conditions: [] });

        expect(saveCurrentButton(wrapper)?.getAttribute("aria-disabled")).toBe(
            "true",
        );
        wrapper.unmount();
    });

    it("is enabled when the query has criteria", () => {
        const wrapper = mountWithQuery({
            operator: "and",
            conditions: [{ id: "label", facet: "label", value: "Xylophone" }],
        });

        expect(saveCurrentButton(wrapper)?.getAttribute("aria-disabled")).toBe(
            "false",
        );
        wrapper.unmount();
    });
});
