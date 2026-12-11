import { ref } from "vue";

import { fetchLingoResourcePartial } from "@/arches_lingo/api.ts";

import type { ResourceSummary } from "@/arches_lingo/types";

const NAME_NODEGROUP_ALIAS = "name";

export function useResourceNameEditor() {
    const selectedResourceInstanceId = ref<string | null>(null);
    const selectedTileId = ref<string | null>(null);
    const isLoadingTile = ref(false);
    const tileFetchError = ref<unknown>();
    const editorKey = ref(0);
    let lastSelectedResource: ResourceSummary | null = null;

    async function selectResource(resource: ResourceSummary) {
        lastSelectedResource = resource;
        selectedResourceInstanceId.value = resource.resourceinstanceid;
        isLoadingTile.value = true;
        tileFetchError.value = undefined;

        try {
            const partialData = await fetchLingoResourcePartial(
                resource.graph_slug,
                resource.resourceinstanceid,
                NAME_NODEGROUP_ALIAS,
            );
            const nameTiles = partialData?.aliased_data?.name;
            const nameTile = Array.isArray(nameTiles)
                ? nameTiles[0]
                : nameTiles;
            selectedTileId.value = nameTile?.tileid ?? null;
        } catch (error) {
            // Without the name tile id the form would create a second name
            // tile, so show the error instead of a blank form.
            selectedTileId.value = null;
            tileFetchError.value = error;
        }

        editorKey.value++;
        isLoadingTile.value = false;
    }

    function retrySelectResource() {
        if (lastSelectedResource) {
            selectResource(lastSelectedResource);
        }
    }

    function clearSelection() {
        lastSelectedResource = null;
        tileFetchError.value = undefined;
        selectedResourceInstanceId.value = null;
        selectedTileId.value = null;
        editorKey.value++;
    }

    return {
        selectedResourceInstanceId,
        selectedTileId,
        isLoadingTile,
        tileFetchError,
        editorKey,
        selectResource,
        retrySelectResource,
        clearSelection,
        NAME_NODEGROUP_ALIAS,
    };
}
