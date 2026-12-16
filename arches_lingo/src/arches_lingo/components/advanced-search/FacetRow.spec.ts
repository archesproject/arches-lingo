import { createPinia, setActivePinia } from "pinia";
import OpenVue from "openvue/config";
import Select from "openvue/select";
import { mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";

import FacetRow from "@/arches_lingo/components/advanced-search/FacetRow.vue";

import type { VueWrapper } from "@vue/test-utils";

import type {
    AdvancedSearchOptions,
    FacetType,
    SearchCondition,
} from "@/arches_lingo/types.ts";

vi.mock("vue3-gettext", () => ({
    useGettext: () => ({
        $gettext: (text: string) => text,
        interpolate: (text: string) => text,
    }),
}));

const OPTIONS = {
    languages: [{ code: "en", name: "English" }],
    schemes: [{ id: "scheme-1", labels: [] }],
    lifecycle_states: [{ id: "state-1", name: "Approved" }],
    label_types: [{ value: "label-type-1", label: "Preferred" }],
    note_types: [{ value: "note-type-1", label: "Definition" }],
    concept_types: [],
} as unknown as AdvancedSearchOptions;

function mountFacet(facet: FacetType): VueWrapper {
    const condition: SearchCondition = { id: "condition", facet, value: "" };
    return mount(FacetRow, {
        props: {
            condition,
            options: OPTIONS,
            conceptSets: [],
            conditionPosition: "1",
        },
        global: { plugins: [OpenVue] },
    });
}

function selectWithOptions(wrapper: VueWrapper, options: unknown[]) {
    return wrapper
        .findAllComponents(Select)
        .find(
            (select) =>
                JSON.stringify(select.props("options")) ===
                JSON.stringify(options),
        );
}

describe("FacetRow long value lists", () => {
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

    it("makes the label type, note type, language, lifecycle state and scheme lists filterable", () => {
        const valueListCases: [FacetType, unknown[]][] = [
            ["label", OPTIONS.label_types],
            ["note", OPTIONS.note_types],
            ["lifecycle_state", OPTIONS.lifecycle_states],
            ["language", OPTIONS.languages],
        ];
        for (const [facet, options] of valueListCases) {
            const wrapper = mountFacet(facet);
            expect(selectWithOptions(wrapper, options)?.props("filter")).toBe(
                true,
            );
            wrapper.unmount();
        }

        const schemeWrapper = mountFacet("scheme");
        const schemeSelect = schemeWrapper
            .findAllComponents(Select)
            .find((select) => select.props("placeholder") === "Select scheme");
        expect(schemeSelect?.props("filter")).toBe(true);
        schemeWrapper.unmount();
    });

    it("groups the facet types and lists each facet type exactly once", () => {
        const wrapper = mountFacet("label");
        const facetSelect = wrapper
            .findAllComponents(Select)
            .find((select) => select.props("placeholder") === "Select facet");

        const groups = facetSelect?.props("options") as {
            items: { value: FacetType }[];
        }[];
        const listedFacets = groups.flatMap((group) =>
            group.items.map((item) => item.value),
        );

        expect(facetSelect?.props("optionGroupChildren")).toBe("items");
        expect([...listedFacets].sort()).toEqual([...ALL_FACET_TYPES].sort());
        wrapper.unmount();
    });
});

const ALL_FACET_TYPES: FacetType[] = [
    "label",
    "note",
    "language",
    "concept_type",
    "relationship_hierarchical",
    "relationship_associated",
    "match_uri",
    "scheme",
    "top_concept",
    "uri",
    "identifier",
    "lifecycle_state",
    "concept_set",
    "attribution_source",
    "attribution_contributor",
    "related_image",
];
