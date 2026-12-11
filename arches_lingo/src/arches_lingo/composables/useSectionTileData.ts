import { onMounted, ref, watch } from "vue";

import { fetchTileData } from "@/arches_vue_components/generics/GenericCard/api.ts";
import { useFetchRetry } from "@/arches_lingo/composables/useFetchState.ts";
import { useResourceStore } from "@/arches_lingo/composables/useResourceStore.ts";
import { EDIT } from "@/arches_lingo/constants.ts";

import type { Ref } from "vue";
import type { DataComponentMode } from "@/arches_lingo/types.ts";

export interface SectionTileDataProps {
    mode: DataComponentMode;
    graphSlug: string;
    nodegroupAlias: string;
    resourceInstanceId: string | undefined;
    tileId?: string;
}

export interface SectionTileOptions<Tile> {
    prepareBlankTile?: (blankTile: Tile) => Promise<Tile>;
}

interface SectionTileDataShape<TileData, Tile>
    extends SectionTileOptions<Tile> {
    initialTileData: TileData;
    fromNodegroupValue: (nodegroupValue: unknown) => TileData;
    fromBlankTile: (blankTile: Tile) => TileData;
}

function useSectionTileData<TileData, Tile>(
    props: SectionTileDataProps,
    onEditorLoaded: () => void,
    shape: SectionTileDataShape<TileData, Tile>,
) {
    const isLoading = ref(true);
    const tileData = ref(shape.initialTileData) as Ref<TileData>;
    const fetchError = ref<Error>();

    const shouldCreateNewTile = props.mode === EDIT && !props.tileId;
    const resourceStore = useResourceStore();

    function finishLoading() {
        isLoading.value = false;
        if (props.mode === EDIT) {
            onEditorLoaded();
        }
    }

    watch(
        [() => resourceStore.resource.value, () => resourceStore.error.value],
        ([resource, storeError]) => {
            // A new tile comes from fetchBlankTile, not the shared resource.
            if (shouldCreateNewTile) {
                return;
            }
            if (storeError) {
                fetchError.value = storeError;
                finishLoading();
                return;
            }
            if (resource && props.resourceInstanceId) {
                // Another section's Retry may have reloaded the shared resource.
                fetchError.value = undefined;
                tileData.value = shape.fromNodegroupValue(
                    resource.aliased_data?.[props.nodegroupAlias],
                );
                finishLoading();
            }
        },
        { immediate: true },
    );

    async function fetchBlankTile() {
        isLoading.value = true;
        fetchError.value = undefined;
        try {
            let blankTile = (await fetchTileData(
                props.graphSlug,
                props.nodegroupAlias,
            )) as Tile;
            if (shape.prepareBlankTile) {
                blankTile = await shape.prepareBlankTile(blankTile);
            }
            tileData.value = shape.fromBlankTile(blankTile);
        } catch (error) {
            fetchError.value = error as Error;
        } finally {
            finishLoading();
        }
    }

    const retryFetch = useFetchRetry({ fetchError, isLoading }, () => {
        if (shouldCreateNewTile) {
            fetchBlankTile();
            return;
        }
        resourceStore.refreshResource();
    });

    onMounted(async () => {
        if (shouldCreateNewTile) {
            await fetchBlankTile();
        } else if (!props.resourceInstanceId) {
            finishLoading();
        }
    });

    return { isLoading, tileData, fetchError, shouldCreateNewTile, retryFetch };
}

export function useSectionTileList<Tile>(
    props: SectionTileDataProps,
    onEditorLoaded: () => void,
    options: SectionTileOptions<Tile> = {},
) {
    return useSectionTileData<Tile[], Tile>(props, onEditorLoaded, {
        ...options,
        initialTileData: [],
        fromNodegroupValue: (nodegroupValue) =>
            (nodegroupValue ?? []) as Tile[],
        fromBlankTile: (blankTile) => [blankTile],
    });
}

export function useSectionTile<Tile>(
    props: SectionTileDataProps,
    onEditorLoaded: () => void,
    options: SectionTileOptions<Tile> = {},
) {
    return useSectionTileData<Tile | undefined, Tile>(props, onEditorLoaded, {
        ...options,
        initialTileData: undefined,
        fromNodegroupValue: (nodegroupValue) =>
            nodegroupValue as Tile | undefined,
        fromBlankTile: (blankTile) => blankTile,
    });
}
