import { defineComponent, h } from "vue";

import { flushPromises, mount } from "@vue/test-utils";
import OpenVue from "openvue/config";
import { beforeEach, describe, expect, it, vi } from "vitest";

import ExportThesauri from "@/arches_lingo/components/scheme/SchemeHeader/components/ExportThesauri.vue";

import { exportThesaurus } from "@/arches_lingo/api.ts";

import type { ThesaurusExportScope } from "@/arches_lingo/types.ts";

const downloadWorksheet = vi.fn();

vi.mock("openvue/usetoast", () => ({
    useToast: () => ({ add: vi.fn() }),
}));

vi.mock("vue3-gettext", () => ({
    useGettext: () => ({ $gettext: (text: string) => text }),
}));

vi.mock("@/arches_lingo/api.ts", () => ({
    exportThesaurus: vi.fn(),
}));

vi.mock("@/arches_lingo/stores/useUserStore.ts", () => ({
    useUserStore: () => ({ isEditor: true }),
}));

vi.mock(
    "@/arches_lingo/composables/useReconciliationWorksheetDownload.ts",
    () => ({
        useReconciliationWorksheetDownload: () => ({ downloadWorksheet }),
    }),
);

// OpenVue's Dialog renders into a portal; render its header and slots in place.
const DialogStub = defineComponent({
    props: { header: { type: String, default: "" } },
    setup(props, { slots }) {
        return () =>
            h("div", [
                h("h2", props.header),
                slots.default?.(),
                slots.footer?.(),
            ]);
    },
});

function mountDialog(scope: ThesaurusExportScope) {
    return mount(ExportThesauri, {
        props: { scope },
        global: { plugins: [OpenVue], stubs: { Dialog: DialogStub } },
    });
}

async function clickExport(wrapper: ReturnType<typeof mountDialog>) {
    const exportButton = wrapper
        .findAll("button")
        .find((button) => button.text() === "Export");
    await exportButton!.trigger("click");
    await flushPromises();
}

describe("ExportThesauri", () => {
    beforeEach(() => {
        vi.mocked(exportThesaurus).mockReset();
        vi.mocked(exportThesaurus).mockResolvedValue({ status: "queued" });
        downloadWorksheet.mockReset();
    });

    it("exports a concept set by its id", async () => {
        const wrapper = mountDialog({ concept_set_id: 3 });

        await clickExport(wrapper);

        expect(wrapper.find("h2").text()).toBe("Export Concept Set");
        expect(exportThesaurus).toHaveBeenCalledWith(
            { concept_set_id: 3 },
            "xml",
            undefined,
        );
    });

    it.each<[string, ThesaurusExportScope]>([
        ["scheme", { scheme_id: "scheme-1" }],
        ["search", { query: { operator: "and", conditions: [] } }],
    ])("downloads the worksheet for a %s export", async (_scopeKind, scope) => {
        const wrapper = mountDialog(scope);

        await wrapper
            .find('input[id$="-reconciliation-worksheet"]')
            .trigger("change");
        await clickExport(wrapper);

        expect(downloadWorksheet).toHaveBeenCalledWith(scope, undefined);
        expect(exportThesaurus).not.toHaveBeenCalled();
    });

    it("does not offer the worksheet for part of a hierarchy", () => {
        const wrapper = mountDialog({ concept_id: "concept-1" });

        expect(
            wrapper.find('input[id$="-reconciliation-worksheet"]').exists(),
        ).toBe(false);
    });
});
