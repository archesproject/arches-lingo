<script setup lang="ts">
import Skeleton from "openvue/skeleton";

import FetchErrorMessage from "@/arches_lingo/components/generic/FetchErrorMessage.vue";
import SchemeLabelEditor from "@/arches_lingo/components/scheme/SchemeLabel/components/SchemeLabelEditor.vue";
import SchemeLabelViewer from "@/arches_lingo/components/scheme/SchemeLabel/components/SchemeLabelViewer.vue";

import { EDIT, VIEW } from "@/arches_lingo/constants.ts";

import { useResourceStore } from "@/arches_lingo/composables/useResourceStore.ts";
import { useSectionTileList } from "@/arches_lingo/composables/useSectionTileData.ts";
import {
    toExistingLabels,
    useNewTileDefaults,
} from "@/arches_lingo/composables/useNewTileDefaults.ts";

import type {
    AppellativeStatus,
    DataComponentMode,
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

const store = useResourceStore();
const { withLabelDefaults } = useNewTileDefaults();

const { isLoading, tileData, fetchError, shouldCreateNewTile, retryFetch } =
    useSectionTileList<AppellativeStatus>(
        props,
        () => emit("update:isEditorLoading", false),
        {
            prepareBlankTile: async (blankTile) => {
                await store.initialLoad;
                if (store.error.value) {
                    return withLabelDefaults(
                        blankTile,
                        props.graphSlug,
                        undefined,
                    );
                }
                const existingLabels = toExistingLabels(
                    store.resource.value?.aliased_data?.[
                        props.nodegroupAlias
                    ] ?? [],
                );
                return withLabelDefaults(
                    blankTile,
                    props.graphSlug,
                    existingLabels,
                );
            },
        },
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
    <template v-else>
        <SchemeLabelViewer
            v-if="mode === VIEW"
            :tile-data="tileData"
            :section-title="props.sectionTitle"
            :graph-slug="props.graphSlug"
            :nodegroup-alias="props.nodegroupAlias"
            :component-name="props.componentName"
            :resource-instance-id="props.resourceInstanceId"
        />
        <SchemeLabelEditor
            v-else-if="mode === EDIT"
            :tile-data="
                tileData.find((tileDatum) => {
                    if (shouldCreateNewTile) {
                        return !tileDatum.tileid;
                    }

                    return tileDatum.tileid === props.tileId;
                })
            "
            :component-name="props.componentName"
            :section-title="props.sectionTitle"
            :graph-slug="props.graphSlug"
            :nodegroup-alias="props.nodegroupAlias"
            :resource-instance-id="props.resourceInstanceId"
            :tile-id="props.tileId"
        />
    </template>
</template>
