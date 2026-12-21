<script setup lang="ts">
import Skeleton from "openvue/skeleton";

import FetchErrorMessage from "@/arches_lingo/components/generic/FetchErrorMessage.vue";
import ConceptNoteEditor from "@/arches_lingo/components/concept/ConceptNote/components/ConceptNoteEditor.vue";
import ConceptNoteViewer from "@/arches_lingo/components/concept/ConceptNote/components/ConceptNoteViewer.vue";

import { EDIT, VIEW } from "@/arches_lingo/constants.ts";

import { useSectionTileList } from "@/arches_lingo/composables/useSectionTileData.ts";
import { useNewTileDefaults } from "@/arches_lingo/composables/useNewTileDefaults.ts";

import type {
    DataComponentMode,
    ConceptStatement,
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

const { withNoteDefaults } = useNewTileDefaults();

const { isLoading, tileData, fetchError, shouldCreateNewTile, retryFetch } =
    useSectionTileList<ConceptStatement>(
        props,
        () => emit("update:isEditorLoading", false),
        { prepareBlankTile: withNoteDefaults },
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
        <ConceptNoteViewer
            v-if="mode === VIEW"
            :component-name="props.componentName"
            :graph-slug="props.graphSlug"
            :nodegroup-alias="props.nodegroupAlias"
            :section-title="props.sectionTitle"
            :resource-instance-id="props.resourceInstanceId"
            :tile-data="tileData"
        />
        <ConceptNoteEditor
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
