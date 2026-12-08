import { afterEach, describe, expect, it, vi } from "vitest";
import { enableAutoUnmount, flushPromises, mount } from "@vue/test-utils";
import { ref } from "vue";

import type { ConceptMergeHistoryEntry } from "@/arches_lingo/types.ts";

const resource = ref<object | null>(null);

vi.mock("@/arches_lingo/api.ts", () => ({
    fetchConceptMergeHistory: vi.fn(),
}));

vi.mock("@/arches_lingo/composables/useResourceStore.ts", () => ({
    useResourceStore: () => ({ resource }),
}));

vi.mock("@/arches_lingo/stores/useLanguageStore.ts", () => ({
    useLanguageStore: () => ({
        selectedLanguage: ref({ code: "en" }),
        systemLanguage: ref({ code: "en" }),
    }),
}));

vi.mock("vue3-gettext", () => ({
    useGettext: () => ({
        $gettext: (message: string) => message,
        interpolate: (message: string, values: { name: string }) =>
            message.replace("%{name}", values.name),
    }),
}));

import { fetchConceptMergeHistory } from "@/arches_lingo/api.ts";
import ConceptMergeHistory from "@/arches_lingo/components/concept/ConceptHeader/components/ConceptMergeHistory.vue";

function buildEntry(
    overrides: Partial<ConceptMergeHistoryEntry>,
): ConceptMergeHistoryEntry {
    return {
        id: 1,
        created: "2026-12-01T00:00:00Z",
        direction: "absorbed",
        is_cross_scheme: false,
        counterpart_concept_id: "counterpart",
        counterpart_concept_labels: [
            {
                value: "Amphora",
                language_id: "en",
                valuetype_id: "prefLabel",
            } as ConceptMergeHistoryEntry["counterpart_concept_labels"][number],
        ],
        counterpart_concept_exists: false,
        ...overrides,
    };
}

async function mountWithHistory(entries: ConceptMergeHistoryEntry[]) {
    vi.mocked(fetchConceptMergeHistory).mockResolvedValue(entries);
    const wrapper = mount(ConceptMergeHistory, {
        props: { resourceInstanceId: "concept" },
        global: { stubs: { Button: true } },
    });
    await flushPromises();
    return wrapper;
}

describe("ConceptMergeHistory", () => {
    enableAutoUnmount(afterEach);

    it.each([
        ["merged_into", false, "Merged into Amphora (deleted)"],
        ["absorbed", false, "Merged from Amphora (deleted)"],
        ["absorbed", true, "Values copied from Amphora (deleted)"],
    ] as const)(
        "describes a %s entry (cross-scheme: %s) whose counterpart was deleted",
        async (direction, isCrossScheme, expectedText) => {
            const wrapper = await mountWithHistory([
                buildEntry({ direction, is_cross_scheme: isCrossScheme }),
            ]);

            expect(wrapper.text()).toContain(expectedText);
        },
    );

    it("fetches once on mount, and again only when the loaded resource changes", async () => {
        vi.mocked(fetchConceptMergeHistory).mockClear();
        resource.value = null;
        await mountWithHistory([]);

        resource.value = { resourceinstanceid: "concept" };
        await flushPromises();
        expect(fetchConceptMergeHistory).toHaveBeenCalledTimes(1);

        resource.value = { resourceinstanceid: "concept", merged: true };
        await flushPromises();
        expect(fetchConceptMergeHistory).toHaveBeenCalledTimes(2);
    });
});
