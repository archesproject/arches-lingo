import { describe, expect, it, vi } from "vitest";
import { mount } from "@vue/test-utils";
import { defineComponent, nextTick, ref } from "vue";

vi.mock("@/arches_vue_components/generics/GenericCard/api.ts", () => ({
    fetchTileData: vi.fn(),
}));

import { fetchTileData } from "@/arches_vue_components/generics/GenericCard/api.ts";
import { RESOURCE_STORE_KEY } from "@/arches_lingo/composables/useResourceStore.ts";
import { useSectionTileList } from "@/arches_lingo/composables/useSectionTileData.ts";
import { EDIT, VIEW } from "@/arches_lingo/constants.ts";

import type { ResourceStore } from "@/arches_lingo/composables/useResourceStore.ts";
import type { SectionTileOptions } from "@/arches_lingo/composables/useSectionTileData.ts";

interface TestTile {
    tileid: string | null;
    note?: string;
}

function mountSection(
    mode: typeof EDIT | typeof VIEW,
    options?: SectionTileOptions<TestTile>,
) {
    const resource = ref<unknown>(null);
    const storeError = ref<Error | null>(null);
    const refreshResource = vi.fn();
    const resourceStore = {
        resource,
        error: storeError,
        refreshResource,
    } as unknown as ResourceStore;
    const onEditorLoaded = vi.fn();

    let section!: ReturnType<typeof useSectionTileList<TestTile>>;
    const wrapper = mount(
        defineComponent({
            setup() {
                section = useSectionTileList<TestTile>(
                    {
                        mode,
                        graphSlug: "concept",
                        nodegroupAlias: "appellative_status",
                        resourceInstanceId: "concept-id",
                    },
                    onEditorLoaded,
                    options,
                );
                return () => null;
            },
        }),
        {
            global: {
                provide: { [RESOURCE_STORE_KEY as symbol]: resourceStore },
            },
        },
    );

    return {
        section,
        resource,
        storeError,
        refreshResource,
        onEditorLoaded,
        wrapper,
    };
}

describe("useSectionTileData", () => {
    it("finishes loading only after prepareBlankTile has run", async () => {
        vi.mocked(fetchTileData).mockResolvedValue({ tileid: null });
        const { section, onEditorLoaded } = mountSection(EDIT, {
            prepareBlankTile: async (blankTile) => ({
                ...blankTile,
                note: "default",
            }),
        });

        expect(section.isLoading.value).toBe(true);
        await vi.waitFor(() => expect(section.isLoading.value).toBe(false));

        expect(section.tileData.value).toEqual([
            { tileid: null, note: "default" },
        ]);
        expect(onEditorLoaded).toHaveBeenCalledOnce();
    });

    it("ignores a shared resource error while a new tile loads", async () => {
        let resolveBlankTile!: (blankTile: TestTile) => void;
        vi.mocked(fetchTileData).mockReturnValue(
            new Promise((resolve) => {
                resolveBlankTile = resolve;
            }) as ReturnType<typeof fetchTileData>,
        );
        const { section, storeError, onEditorLoaded } = mountSection(EDIT);

        storeError.value = new Error("Network down");
        await nextTick();
        expect(section.isLoading.value).toBe(true);
        expect(onEditorLoaded).not.toHaveBeenCalled();

        resolveBlankTile({ tileid: null });
        await vi.waitFor(() => expect(section.isLoading.value).toBe(false));

        expect(section.fetchError.value).toBeUndefined();
        expect(section.tileData.value).toEqual([{ tileid: null }]);
        expect(onEditorLoaded).toHaveBeenCalledOnce();
    });

    it("clears a shared resource error once another section's Retry reloads it", async () => {
        const { section, resource, storeError, refreshResource } =
            mountSection(VIEW);

        storeError.value = new Error("Network down");
        await vi.waitFor(() => expect(section.fetchError.value).toBeTruthy());

        section.retryFetch();
        expect(refreshResource).toHaveBeenCalledOnce();

        storeError.value = null;
        resource.value = {
            aliased_data: { appellative_status: [{ tileid: "a" }] },
        };
        await vi.waitFor(() => expect(section.isLoading.value).toBe(false));

        expect(section.fetchError.value).toBeUndefined();
        expect(section.tileData.value).toEqual([{ tileid: "a" }]);
    });
});
