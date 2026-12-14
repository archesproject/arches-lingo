<script setup lang="ts">
import { watch, ref } from "vue";

import Skeleton from "openvue/skeleton";

import FetchErrorMessage from "@/arches_lingo/components/generic/FetchErrorMessage.vue";
import ConceptRelationshipEditor from "@/arches_lingo/components/concept/ConceptRelationship/components/ConceptRelationshipEditor.vue";
import ConceptRelationshipViewer from "@/arches_lingo/components/concept/ConceptRelationship/components/ConceptRelationshipViewer.vue";

import { EDIT, VIEW } from "@/arches_lingo/constants.ts";

import { fetchTileData } from "@/arches_vue_components/generics/GenericCard/api.ts";
import { fetchConceptRelationships } from "@/arches_lingo/api.ts";

import type {
    ConceptRelationStatus,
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

const isLoading = ref(true);
const tileData = ref<ConceptRelationStatus[]>([]);
const fetchError = ref();
const schemeId = ref<string>();

const shouldCreateNewTile = Boolean(props.mode === EDIT && !props.tileId);

async function fetchSection() {
    isLoading.value = true;
    fetchError.value = undefined;
    try {
        const sectionValue = props.resourceInstanceId
            ? await fetchConceptRelationships(props.resourceInstanceId)
            : undefined;
        schemeId.value = sectionValue?.scheme_id;
        if (
            props.resourceInstanceId &&
            (props.mode === VIEW || !shouldCreateNewTile)
        ) {
            tileData.value = sectionValue?.data;
        } else if (shouldCreateNewTile) {
            const blankTileData = await fetchTileData(
                props.graphSlug,
                props.nodegroupAlias,
            );
            tileData.value = [
                blankTileData as unknown as ConceptRelationStatus,
            ];
        }
    } catch (error) {
        fetchError.value = error;
    } finally {
        isLoading.value = false;
        if (props.mode === EDIT) emit("update:isEditorLoading", false);
    }
}

watch(() => props.resourceInstanceId, fetchSection, { immediate: true });
</script>

<template>
    <Skeleton
        v-if="isLoading"
        style="width: 100%"
    />
    <FetchErrorMessage
        v-else-if="fetchError"
        :error="fetchError"
        @retry="fetchSection"
    />
    <template v-else>
        <ConceptRelationshipViewer
            v-if="mode === VIEW"
            :component-name="props.componentName"
            :graph-slug="props.graphSlug"
            :nodegroup-alias="props.nodegroupAlias"
            :resource-instance-id="props.resourceInstanceId"
            :section-title="props.sectionTitle"
            :tile-data="tileData"
            :scheme="schemeId"
        />
        <ConceptRelationshipEditor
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
            :scheme="schemeId"
        />
    </template>
</template>
