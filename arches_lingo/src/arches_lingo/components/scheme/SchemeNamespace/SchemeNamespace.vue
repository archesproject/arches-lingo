<script setup lang="ts">
import Skeleton from "openvue/skeleton";

import FetchErrorMessage from "@/arches_lingo/components/generic/FetchErrorMessage.vue";
import SchemeNamespaceEditor from "@/arches_lingo/components/scheme/SchemeNamespace/components/SchemeNamespaceEditor.vue";
import SchemeNamespaceViewer from "@/arches_lingo/components/scheme/SchemeNamespace/components/SchemeNamespaceViewer.vue";

import { EDIT, VIEW } from "@/arches_lingo/constants.ts";

import { useSectionTile } from "@/arches_lingo/composables/useSectionTileData.ts";

import type {
    SchemeNamespace,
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

const { isLoading, tileData, fetchError, retryFetch } =
    useSectionTile<SchemeNamespace>(props, () =>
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
        <SchemeNamespaceViewer
            v-if="mode === VIEW"
            :component-name="props.componentName"
            :graph-slug="props.graphSlug"
            :resource-instance-id="props.resourceInstanceId"
            :section-title="props.sectionTitle"
            :tile-data="tileData"
        />
        <SchemeNamespaceEditor
            v-else-if="mode === EDIT"
            :component-name="props.componentName"
            :graph-slug="props.graphSlug"
            :nodegroup-alias="props.nodegroupAlias"
            :resource-instance-id="props.resourceInstanceId"
            :section-title="props.sectionTitle"
            :tile-data="tileData"
            :tile-id="props.tileId"
        />
    </template>
</template>
