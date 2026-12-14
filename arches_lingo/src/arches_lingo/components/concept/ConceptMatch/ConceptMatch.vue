<script setup lang="ts">
import Skeleton from "openvue/skeleton";

import FetchErrorMessage from "@/arches_lingo/components/generic/FetchErrorMessage.vue";
import ConceptMatchEditor from "@/arches_lingo/components/concept/ConceptMatch/components/ConceptMatchEditor.vue";
import ConceptMatchViewer from "@/arches_lingo/components/concept/ConceptMatch/components/ConceptMatchViewer.vue";

import { EDIT, VIEW } from "@/arches_lingo/constants.ts";

import { useSectionTileList } from "@/arches_lingo/composables/useSectionTileData.ts";

import type {
    ConceptMatchStatus,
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

const { isLoading, tileData, fetchError, shouldCreateNewTile, retryFetch } =
    useSectionTileList<ConceptMatchStatus>(props, () =>
        emit("update:isEditorLoading", false),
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
        <ConceptMatchViewer
            v-if="mode === VIEW"
            :component-name="props.componentName"
            :graph-slug="props.graphSlug"
            :nodegroup-alias="props.nodegroupAlias"
            :resource-instance-id="props.resourceInstanceId"
            :section-title="props.sectionTitle"
            :tile-data="tileData"
        />
        <ConceptMatchEditor
            v-else-if="mode === EDIT"
            :component-name="props.componentName"
            :graph-slug="props.graphSlug"
            :nodegroup-alias="props.nodegroupAlias"
            :resource-instance-id="props.resourceInstanceId"
            :section-title="props.sectionTitle"
            :tile-data="
                tileData.find((tileDatum) => {
                    if (shouldCreateNewTile) {
                        return !tileDatum.tileid;
                    }

                    return tileDatum.tileid === props.tileId;
                })
            "
            :tile-id="props.tileId"
        />
    </template>
</template>
