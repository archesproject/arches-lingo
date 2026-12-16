<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";

import Skeleton from "openvue/skeleton";

import HierarchicalPositionViewer from "@/arches_lingo/components/concept/HierarchicalPosition/components/HierarchicalPositionViewer.vue";
import FetchErrorMessage from "@/arches_lingo/components/generic/FetchErrorMessage.vue";
import HierarchicalPositionEditor from "@/arches_lingo/components/concept/HierarchicalPosition/components/HierarchicalPositionEditor.vue";

import { EDIT, VIEW } from "@/arches_lingo/constants.ts";

import { fetchTileData } from "@/arches_vue_components/generics/GenericCard/api.ts";
import { fetchConceptAncestorPaths } from "@/arches_lingo/api.ts";
import { useFetchRetry } from "@/arches_lingo/composables/useFetchState.ts";
import { useResourceStore } from "@/arches_lingo/composables/useResourceStore.ts";

import type {
    ConceptClassificationStatus,
    DataComponentMode,
    SearchResultHierarchy,
} from "@/arches_lingo/types.ts";

const props = defineProps<{
    mode: DataComponentMode;
    sectionTitle: string;
    componentName: string;
    graphSlug: string;
    nodegroupAlias: string;
    resourceInstanceId: string | undefined;
    tileId?: string;
}>();

const emit = defineEmits<{
    (event: "update:isEditorLoading", value: boolean): void;
}>();

const resourceStore = useResourceStore();

const fetchError = ref();
const hierarchicalData = ref<SearchResultHierarchy[]>([]);
const schemeId = ref<string>();
const tileData = ref<ConceptClassificationStatus[]>();
const isTopConcept = ref(false);

const shouldCreateNewTile = computed(
    () => props.mode === EDIT && !props.tileId,
);
const isLoading = ref(
    Boolean(props.resourceInstanceId) || shouldCreateNewTile.value,
);

const activeTileData = computed((): ConceptClassificationStatus | undefined => {
    if (shouldCreateNewTile.value) {
        return tileData.value?.find((tileDatum) => !tileDatum.tileid);
    }
    return tileData.value?.find(
        (tileDatum) => tileDatum.tileid === props.tileId,
    );
});

async function fetchBlankTile() {
    isLoading.value = true;
    fetchError.value = undefined;
    try {
        const blankTileData = await fetchTileData(
            props.graphSlug,
            props.nodegroupAlias,
        );
        tileData.value = [
            blankTileData as unknown as ConceptClassificationStatus,
        ];
    } catch (error) {
        fetchError.value = error;
    } finally {
        isLoading.value = false;
        emit("update:isEditorLoading", false);
    }
}

const retryFetch = useFetchRetry({ fetchError, isLoading }, () => {
    if (shouldCreateNewTile.value) {
        fetchBlankTile();
        return;
    }
    resourceStore.refreshResource();
});

onMounted(async () => {
    if (shouldCreateNewTile.value) {
        await fetchBlankTile();
    }
});

watch(
    [() => resourceStore.resource.value, () => resourceStore.error.value],
    async ([resource, storeError]) => {
        if (storeError) {
            fetchError.value = storeError;
            isLoading.value = false;
            if (props.mode === EDIT) emit("update:isEditorLoading", false);
            return;
        }

        if (!resource || !props.resourceInstanceId || shouldCreateNewTile.value)
            return;

        // Another section's Retry may have reloaded the shared resource.
        fetchError.value = undefined;

        try {
            isTopConcept.value = Boolean(resource.aliased_data?.top_concept_of);

            if (isTopConcept.value) {
                isLoading.value = false;
                if (props.mode === EDIT) emit("update:isEditorLoading", false);
                return;
            }

            tileData.value = resource.aliased_data?.[
                props.nodegroupAlias
            ] as ConceptClassificationStatus[];

            const ancestorPaths = await fetchConceptAncestorPaths(
                props.resourceInstanceId!,
            );

            const paths = ancestorPaths as SearchResultHierarchy[];
            schemeId.value = paths[0]?.searchResults[0]?.id;
            hierarchicalData.value = paths;

            for (const datum of hierarchicalData.value) {
                const pathLength = datum.searchResults.length;
                const parentId = datum.searchResults[pathLength - 2]?.id;
                if (!parentId) continue;
                const match = tileData.value?.find((tile) => {
                    const nodeData =
                        tile.aliased_data
                            .classification_status_ascribed_classification;
                    return nodeData?.node_value?.some(
                        (nodeValue) => nodeValue.resourceId === parentId,
                    );
                });
                if (match) datum.tileid = match.tileid;
            }
        } catch (error) {
            fetchError.value = error;
        } finally {
            isLoading.value = false;
            if (props.mode === EDIT) emit("update:isEditorLoading", false);
        }
    },
    { immediate: true },
);
</script>

<template>
    <Skeleton
        v-if="isLoading"
        style="width: 100%"
    />
    <FetchErrorMessage
        v-else-if="fetchError"
        :error="fetchError"
        @retry="retryFetch"
    />
    <template v-else-if="!isTopConcept">
        <HierarchicalPositionViewer
            v-if="mode === VIEW"
            :component-name="props.componentName"
            :data="hierarchicalData"
            :graph-slug="props.graphSlug"
            :nodegroup-alias="props.nodegroupAlias"
            :resource-instance-id="props.resourceInstanceId"
            :section-title="props.sectionTitle"
            :scheme="schemeId"
        />
        <HierarchicalPositionEditor
            v-else-if="mode === EDIT"
            :component-name="props.componentName"
            :graph-slug="props.graphSlug"
            :nodegroup-alias="props.nodegroupAlias"
            :resource-instance-id="props.resourceInstanceId"
            :section-title="props.sectionTitle"
            :scheme="schemeId"
            :tile-data="activeTileData"
            :tile-id="props.tileId"
        />
    </template>
</template>
